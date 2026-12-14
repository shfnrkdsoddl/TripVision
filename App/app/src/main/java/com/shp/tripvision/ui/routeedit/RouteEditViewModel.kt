package com.shp.tripvision.ui.routeedit

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.navigation.toRoute
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.repository.RouteRepository
import com.shp.tripvision.navigation.RouteEditGraph
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit
import javax.inject.Inject

data class RouteEditUiState(
    val isNew: Boolean = true,
    val title: String = "",
    val startDate: LocalDate = LocalDate.now(),
    val stops: List<RouteStop> = emptyList(),
    val isSaving: Boolean = false,
    val savedRouteId: Long? = null
) {
    val canSave: Boolean get() = title.isNotBlank() && !isSaving
}

@HiltViewModel
class RouteEditViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: RouteRepository
) : ViewModel() {
    private val routeId = savedStateHandle.toRoute<RouteEditGraph>().routeId
    private val _uiState = MutableStateFlow(RouteEditUiState(isNew = routeId == 0L))
    val uiState: StateFlow<RouteEditUiState> = _uiState.asStateFlow()

    private var nextTempStopId = -1L

    //불러온 경로의 하루 정보(출발지·도착지·구간). 편집 화면은 아직 장소만 다루므로 저장할 때 이어 붙인다 (임시 다리)
    private var loadedDays: List<RouteDay> = emptyList()

    init {
        if (routeId != 0L) loadRoute()
    }

    private fun loadRoute() {
        viewModelScope.launch {
            val route = repository.getRoute(routeId).first() ?: return@launch
            loadedDays = route.days
            _uiState.update {
                it.copy(
                    title = route.title,
                    startDate = route.startDate,
                    stops = route.allStops.sortedBy { stop -> stop.visitAt }
                )
            }
        }
    }

    fun onTitleChange(title: String) = _uiState.update { it.copy(title = title) }

    /** 시작일을 바꾸면 모든 장소의 날짜를 바뀐 일수만큼 함께 옮긴다. 일차와 시각은 그대로다. */
    fun onStartDateChange(date: LocalDate) = _uiState.update { state ->
        val days = ChronoUnit.DAYS.between(state.startDate, date)
        state.copy(
            startDate = date,
            stops = state.stops.map { it.copy(visitAt = it.visitAt.plusDays(days)) }
        )
    }

    fun addPlace(place: Place) {
        val stopId = nextTempStopId--
        _uiState.update { state ->
            val stop = RouteStop(
                id = stopId,
                order = state.stops.size,
                visitAt = nextVisitAt(state.startDate, state.stops),
                place = place
            )
            state.copy(stops = state.stops + stop)
        }
    }

    fun onVisitAtChange(stopId: Long, visitAt: LocalDateTime) = _uiState.update { state ->
        state.copy(
            stops = state.stops
                .map { if (it.id == stopId) it.copy(visitAt = visitAt) else it }
                .sortedBy { it.visitAt }
        )
    }

    fun removeStop(stopId: Long) = _uiState.update { state ->
        state.copy(stops = state.stops.filterNot { it.id == stopId })
    }

    /**
     * 같은 날짜 안에서 장소 순서를 바꾼다. 방문 시각 칸은 제자리에 두고 장소만 옮긴다.
     * 다른 날짜로 넘어가려는 이동은 무시한다(날짜는 날짜 버튼으로 바꾼다).
     */
    fun moveStop(fromId: Long, toId: Long) = _uiState.update { state ->
        val from = state.stops.indexOfFirst { it.id == fromId }
        val to = state.stops.indexOfFirst { it.id == toId }
        if (from < 0 || to < 0) return@update state
        if (state.stops[from].visitAt.toLocalDate() != state.stops[to].visitAt.toLocalDate()) {
            return@update state
        }
        val slots = state.stops.map { it.visitAt }
        val moved = state.stops.toMutableList().apply { add(to, removeAt(from)) }
        state.copy(stops = moved.mapIndexed { index, stop -> stop.copy(visitAt = slots[index]) })
    }

    fun save() {
        val state = _uiState.value
        if (!state.canSave) return
        _uiState.update { it.copy(isSaving = true) }
        viewModelScope.launch {
            val id = repository.saveRoute(
                Route(
                    id = routeId,
                    title = state.title.trim(),
                    days = toDays(state.startDate, state.stops, loadedDays),
                )
            )
            _uiState.update { it.copy(savedRouteId = id) }
        }
    }
}

/*
 * 임시 다리 (12-14 E-a): 편집 화면은 아직 장소의 visitAt으로 날짜를 정한다.
 * 저장할 때 날짜별 RouteDay로 묶고, 불러올 때 있던 하루 정보(출발지·도착지·구간)를 이어 붙인다.
 * - 시작 날짜의 하루는 장소가 없어도 둔다 (Route.days는 비지 않는다)
 * - 그날 장소(순서·장소)가 그대로면 구간과 계산 상태를 유지하고, 바뀌었으면 구간을 비우고 "계산 필요"
 * 6단계에서 편집 상태를 날짜 단위로 바꾸면 이 함수는 지운다.
 */
internal fun toDays(startDate: LocalDate, stops: List<RouteStop>, previous: List<RouteDay>): List<RouteDay> {
    val byDate = stops.sortedBy { it.visitAt }.groupBy { it.visitAt.toLocalDate() }
    val old = previous.associateBy { it.date }
    return (byDate.keys + startDate).sorted().map { date ->
        val dayStops = byDate[date].orEmpty().mapIndexed { index, stop -> stop.copy(order = index) }
        val before = old[date]
        val sameStops = before != null &&
                before.stops.map { it.id to it.place.contentId } == dayStops.map { it.id to it.place.contentId }
        (before ?: RouteDay(date = date)).copy(
            stops = dayStops,
            legs = if (sameStops) before!!.legs else emptyList(),
            needsCalc = if (sameStops) before!!.needsCalc else true,
        )
    }
}

internal fun nextVisitAt(startDate: LocalDate, stops: List<RouteStop>): LocalDateTime =
    stops.maxOfOrNull { it.visitAt }?.plusHours(2) ?: startDate.atTime(10, 0)