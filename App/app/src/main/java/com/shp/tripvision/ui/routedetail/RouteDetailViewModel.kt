package com.shp.tripvision.ui.routedetail

import android.util.Log
import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.navigation.toRoute
import com.shp.tripvision.data.model.Alternative
import com.shp.tripvision.data.model.LegRequest
import com.shp.tripvision.data.model.Recommendation
import com.shp.tripvision.data.model.RejectReason
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.data.model.TravelMode
import com.shp.tripvision.data.repository.RecommendRepository
import com.shp.tripvision.data.repository.RouteRepository
import com.shp.tripvision.data.repository.RoutingRepository
import com.shp.tripvision.data.repository.WeatherRepository
import com.shp.tripvision.navigation.RouteDetailRoute
import com.shp.tripvision.schedule.isStale
import com.shp.tripvision.schedule.planLegs
import com.shp.tripvision.schedule.withLegs
import com.shp.tripvision.schedule.withReplacedLeg
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.LocalDateTime
import javax.inject.Inject

enum class WeatherStatus { LOADING, LOADED, FAILED }

data class WeatherState(
    val status: WeatherStatus = WeatherStatus.LOADING,
    val byStop: Map<Long, StopWeather> = emptyMap()
)

sealed interface RecommendState {
    data object Hidden : RecommendState
    data class Loading(val target: RouteStop) : RecommendState
    data class Loaded(
        val target: RouteStop,
        val result: Recommendation,
        val askingReason: Boolean = false
    ) : RecommendState

    data class Failed(val target: RouteStop) : RecommendState
}

data class RouteDetailUiState(
    val isLoading: Boolean = true,
    val route: Route? = null,
    val weather: WeatherState = WeatherState(),
    val recommend: RecommendState = RecommendState.Hidden,
    val changingLeg: Boolean = false,
    val recalculatingDate: LocalDate? = null,   //"다시 계산" 중인 날
)

@OptIn(ExperimentalCoroutinesApi::class)
@HiltViewModel
class RouteDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: RouteRepository,
    private val weatherRepository: WeatherRepository,
    private val recommendRepository: RecommendRepository,
    private val routingRepository: RoutingRepository,
) : ViewModel() {
    private val routeId = savedStateHandle.toRoute<RouteDetailRoute>().routeId
    private val route: Flow<Route?> = repository.getRoute(routeId)

    // 장소나 방문 시각이 바뀔 때만 다시 묻는다. 제목만 바꾼 저장에는 날씨를 다시 확인하지 않는다.
    // flatMapLatest: 확인 중에 경로가 또 바뀌면 이전 요청을 취소하고 새로 묻는다.
    private val weather: Flow<WeatherState> = route
        .map { it?.calculatedStops.orEmpty() }
        .distinctUntilChanged { old, new -> old.weatherKey() == new.weatherKey() }
        .flatMapLatest { stops ->
            flow {
                emit(WeatherState(WeatherStatus.LOADING))
                emit(
                    try {
                        WeatherState(WeatherStatus.LOADED, weatherRepository.checkRain(stops))
                    } catch (e: CancellationException) {
                        throw e
                    } catch (e: Exception) {
                        WeatherState(WeatherStatus.FAILED)
                    }
                )
            }
        }

    private val recommendState = MutableStateFlow<RecommendState>(RecommendState.Hidden)
    private var recommendJob: Job? = null

    private val changingLeg = MutableStateFlow(false)

    private val recalculating = MutableStateFlow<LocalDate?>(null)

    //스낵바처럼 한 번만 보여 줄 메시지. StateFlow는 마지막 값을 다시 내보내서 화면 회전 때 같은 메시지가 또 뜬다
    private val _messages = Channel<String>(Channel.BUFFERED)
    val messages: Flow<String> = _messages.receiveAsFlow()

    val uiState: StateFlow<RouteDetailUiState> =
        combine(route, weather, recommendState, changingLeg, recalculating) { route, weather, recommend, changing, recalcDate ->
            RouteDetailUiState(
                isLoading = false,
                route = route,
                weather = weather,
                recommend = recommend,
                changingLeg = changing,
                recalculatingDate = recalcDate,
            )
        }.stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = RouteDetailUiState()
        )

    fun requestRecommendation(target: RouteStop) {
        // 그날 장소만 보낸다. 경로 전체를 보내면 하루의 마지막 장소의 다음 장소가 다음 날 첫 장소가 된다
        val stops = uiState.value.route?.days
            ?.firstOrNull { day -> day.stops.any { it.id == target.id } }
            ?.stops
            ?: return
        recommendJob?.cancel()
        recommendState.value = RecommendState.Loading(target)
        recommendJob = viewModelScope.launch {
            recommendState.value = try {
                RecommendState.Loaded(target, recommendRepository.recommend(stops, target))
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                RecommendState.Failed(target)
            }
        }
    }

    //사유를 고르는 중에 닫으면 이미 거절한 것이므로 사유 없는 거절로 보낸다. 그 외에 닫으면 무응답
    fun dismissRecommendation() {
        if ((recommendState.value as? RecommendState.Loaded)?.askingReason == true) {
            rejectRecommendation(emptySet(), null)
            return
        }
        recommendJob?.cancel()
        recommendState.value = RecommendState.Hidden
    }

    //구간 수단 바꾸기 (12-13 결정 5-③·5-④): 그 구간만 서버에 다시 묻고 바로 저장한다. mode = null이면 자동
    //대중교통을 골랐는데 서버가 도보로 답하면(경로 없음 등) 그 이유는 시트가 보여 준다
    fun changeLegMode(date: LocalDate, order: Int, mode: TravelMode?) {
        val route = uiState.value.route ?: return
        val day = route.days.firstOrNull { it.date == date } ?: return
        val leg = day.legs.firstOrNull { it.order == order } ?: return
        if (changingLeg.value || leg.requestedMode == mode) return
        changingLeg.value = true
        viewModelScope.launch {
            try {
                val fetched = routingRepository
                    .computeLegs(listOf(LegRequest(order, leg.fromKey, leg.toKey, mode)))
                    .single()
                repository.saveRoute(
                    route.copy(days = route.days.map { if (it.date == date) it.withReplacedLeg(fetched) else it })
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _messages.trySend("수단을 바꾸지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
            } finally {
                changingLeg.value = false
            }
        }
    }

    //다시 계산 (12-14 U4, 12-16 7-4): 그날 없는 구간과 30일 지난 구간만 서버에 묻고 시각을 다시 계산해 저장한다
    fun recalculateDay(date: LocalDate) {
        val route = uiState.value.route ?: return
        val day = route.days.firstOrNull { it.date == date } ?: return
        if (recalculating.value != null) return
        val now = LocalDateTime.now()
        val plan = day.planLegs { it.isStale(now) } ?: return
        recalculating.value = date
        viewModelScope.launch {
            try {
                val fetched = routingRepository.computeLegs(plan.requests)
                repository.saveRoute(
                    route.copy(days = route.days.map { if (it.date == date) it.withLegs(plan, fetched) else it })
                )
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _messages.trySend("다시 계산하지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
            } finally {
                recalculating.value = null
            }
        }
    }

    //장소 줄(id)은 그대로 두고 장소만 바꾼 뒤, 그날 바뀐 앞뒤 구간만 서버에 묻고 시각을 다시 계산해 저장한다 (12-13 결정 5-④)
    //저장하면 Flow로 목록, 지도, 날씨가 갱신된다.
    fun applyAlternative(target: RouteStop, alternative: Alternative) {
        val route = uiState.value.route ?: return
        val loaded = recommendState.value as? RecommendState.Loaded
        recommendState.value = RecommendState.Hidden
        viewModelScope.launch {
            val replaced = route.days.map { day ->
                day.copy(stops = day.stops.map { if (it.id == target.id) it.copy(place = alternative.place) else it })
            }
            val date = replaced.first { day -> day.stops.any { it.id == target.id } }.date
            val days = replaced.map { if (it.date == date) recalculated(it) else it }
            repository.saveRoute(route.copy(days = days))
            //저장이 끝난 뒤에만 알린다 (저장 실패 처리는 backlog)
            val name = alternative.place.title
            val failed = days.first { it.date == date }.needsCalc
            _messages.trySend(
                "$name${particleRo(name)} 바꿨습니다" + if (failed) ". 이동 시간은 '다시 계산'을 눌러 주세요." else ""
            )
        }
        loaded?.let { sendFeedback { recommendRepository.accept(it.result, alternative) } }
    }

    //바뀐 구간만 서버에 묻고 시각을 계산한다. 서버를 쓸 수 없으면 구간은 그대로 두고 "계산 필요"로 (다시 계산 버튼, 7-4)
    private suspend fun recalculated(day: RouteDay): RouteDay {
        val plan = day.planLegs() ?: return day.copy(needsCalc = true)
        return try {
            day.withLegs(plan, routingRepository.computeLegs(plan.requests))
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            day.copy(needsCalc = true)
        }
    }

    //"마음에 드는 곳이 없어요": 시트를 사유 고르기로 바꾼다. 피드백은 사유를 보내거나 건너뛸 때 보낸다
    fun startReject() {
        val loaded = recommendState.value as? RecommendState.Loaded ?: return
        recommendState.value = loaded.copy(askingReason = true)
    }

    fun rejectRecommendation(reasons: Set<RejectReason>, reasonText: String?) {
        val loaded = recommendState.value as? RecommendState.Loaded
        recommendState.value = RecommendState.Hidden
        loaded?.let { sendFeedback { recommendRepository.reject(it.result, reasons, reasonText) } }
        //사유를 골라 보냈을 때만 인사한다. 건너뛰기·시트 닫기는 사유가 비어 있다
        if (reasons.isNotEmpty()) {
            _messages.trySend("의견 감사합니다. 추천 알고리즘 개선에 반영됩니다.")
        }
    }

    //피드백 전송 실패는 사용자에게 알리지 않는다. 경로 변경은 피드백 전송에 실패하더라도 저장됨.
    private fun sendFeedback(block: suspend () -> Unit) {
        viewModelScope.launch {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.w("RouteDetailViewModel", "피드백 전송 실패", e)
            }
        }
    }

}


private fun List<RouteStop>.weatherKey() =
    map { Triple(it.id, it.place.contentId, it.visitAt) }


/** "~로/~으로". 받침이 없거나 ㄹ 받침이면 "로", 그 밖의 받침은 "으로". 한글로 끝나지 않으면 "(으)로" */
internal fun particleRo(word: String): String {
    val last = word.lastOrNull() ?: return "(으)로"
    if (last !in '가'..'힣') return "(으)로"
    val jong = (last - '가') % 28
    return if (jong == 0 || jong == 8) "로" else "으로"
}