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

    fun onStartDateChange(date: LocalDate) = _uiState.update { it.copy(startDate = date) }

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