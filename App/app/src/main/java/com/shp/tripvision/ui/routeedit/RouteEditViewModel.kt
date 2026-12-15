package com.shp.tripvision.ui.routeedit

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.navigation.toRoute
import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.repository.RouteRepository
import com.shp.tripvision.data.repository.RoutingRepository
import com.shp.tripvision.navigation.RouteEditGraph
import com.shp.tripvision.schedule.applyFetchedLegs
import com.shp.tripvision.schedule.planLegs
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import retrofit2.HttpException
import java.io.IOException
import java.time.LocalDate
import java.time.LocalTime
import javax.inject.Inject

//편집 상태는 날짜 단위 (12-14 M-B). 하루 목록을 바꾸는 규칙은 DayEditing.kt의 순수 함수에 있다.
data class RouteEditUiState(
    val isNew: Boolean = true,
    val title: String = "",
    val days: List<RouteDay> = newDays(LocalDate.now()),
    val isSaving: Boolean = false,
    val savedRouteId: Long? = null
) {
    val startDate: LocalDate get() = days.first().date
    val canSave: Boolean get() = title.isNotBlank() && !isSaving
}

@HiltViewModel
class RouteEditViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: RouteRepository,
    private val routingRepository: RoutingRepository,
) : ViewModel() {
    private val routeId = savedStateHandle.toRoute<RouteEditGraph>().routeId
    private val _uiState = MutableStateFlow(RouteEditUiState(isNew = routeId == 0L))
    val uiState: StateFlow<RouteEditUiState> = _uiState.asStateFlow()

    private var nextTempStopId = -1L

    //"+ 장소 추가"를 누른 날. 장소 검색 화면에서 고르고 돌아오면 그날 맨 끝에 붙인다
    private var addTargetDate: LocalDate? = null

    //출발지·도착지를 고르러 간 날과 줄(true = 출발). 고르고 돌아오면 그 줄에 넣는다
    private var endpointTarget: Pair<LocalDate, Boolean>? = null

    init {
        if (routeId != 0L) loadRoute()
    }

    private fun loadRoute() {
        viewModelScope.launch {
            val route = repository.getRoute(routeId).first() ?: return@launch
            _uiState.update { it.copy(title = route.title, days = route.days) }
        }
    }

    fun onTitleChange(title: String) = _uiState.update { it.copy(title = title) }

    fun onStartDateChange(date: LocalDate) = updateDays { it.withStartDate(date) }

    fun addDay() = updateDays { it.addDay() }

    fun removeDay(date: LocalDate) = updateDays { it.removeDay(date) }

    fun onDepartAtChange(date: LocalDate, time: LocalTime) = updateDays { it.setDepartAt(date, time) }

    fun onDeadlineChange(date: LocalDate, time: LocalTime?) = updateDays { it.setDeadline(date, time) }

    fun onAddPlaceClick(date: LocalDate) {
        addTargetDate = date
    }

    fun addPlace(place: Place) {
        val stopId = nextTempStopId--
        updateDays { days ->
            //고른 날이 그사이 지워졌으면 마지막 날에 붙인다
            val date = addTargetDate?.takeIf { target -> days.any { it.date == target } } ?: days.last().date
            days.addStop(date, stopId, place)
        }
    }

    fun removeStop(stopId: Long) = updateDays { it.removeStop(stopId) }

    fun moveStop(fromId: Long, toId: Long) = updateDays { it.moveStop(fromId, toId) }

    fun onEndpointClick(date: LocalDate, isStart: Boolean) {
        endpointTarget = date to isStart
    }

    fun onEndpointPicked(endpoint: Endpoint) {
        val (date, isStart) = endpointTarget ?: return
        updateDays { if (isStart) it.setStart(date, endpoint) else it.setEnd(date, endpoint) }
    }

    fun setStay(stopId: Long, minutes: Int) = updateDays { it.setStay(stopId, minutes) }

    fun moveStopToDay(stopId: Long, date: LocalDate) = updateDays { it.moveStopToDay(stopId, date) }

    //저장할 때 바뀐 구간만 서버에 묻고 시각을 계산한다 (12-13 결정 5-④, R3)
    fun save() {
        val state = _uiState.value
        if (!state.canSave) return
        _uiState.update { it.copy(isSaving = true) }
        viewModelScope.launch {
            val days = calculateDays(state.days)
            val id = repository.saveRoute(Route(id = routeId, title = state.title.trim(), days = days))
            _uiState.update { it.copy(savedRouteId = id) }
        }
    }

    //모든 날의 요청을 한 번에 보낸다. 서버를 쓸 수 없으면(오프라인, 한도, 없는 장소) 구간은 그대로 두고 "계산 필요"로 저장한다
    private suspend fun calculateDays(days: List<RouteDay>): List<RouteDay> {
        val plans = days.map { it.planLegs() }
        val fetched = try {
            routingRepository.computeLegs(plans.flatMap { it?.requests.orEmpty() })
        } catch (e: IOException) {
            return days.map { it.copy(needsCalc = true) }
        } catch (e: HttpException) {
            return days.map { it.copy(needsCalc = true) }
        }
        return applyFetchedLegs(days, plans, fetched)
    }

    private fun updateDays(change: (List<RouteDay>) -> List<RouteDay>) =
        _uiState.update { it.copy(days = change(it.days)) }
}