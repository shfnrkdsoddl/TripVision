package com.shp.tripvision.ui.routeedit

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.navigation.toRoute
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.Route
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

    init {
        if (routeId != 0L) loadRoute()
    }

    private fun loadRoute() {
        viewModelScope.launch {
            val route = repository.getRoute(routeId).first() ?: return@launch
            _uiState.update {
                it.copy(
                    title = route.title,
                    startDate = route.startDate,
                    stops = route.stops.sortedBy { stop -> stop.visitAt }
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
                    startDate = state.startDate,
                    stops = state.stops.mapIndexed { index, stop ->
                        stop.copy(order = index)
                    }
                )
            )
            _uiState.update { it.copy(savedRouteId = id) }
        }
    }
}

internal fun nextVisitAt(startDate: LocalDate, stops: List<RouteStop>): LocalDateTime =
    stops.maxOfOrNull { it.visitAt }?.plusHours(2) ?: startDate.atTime(10, 0)