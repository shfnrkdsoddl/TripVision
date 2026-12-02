package com.shp.tripvision.ui.routedetail

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.navigation.toRoute
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.repository.RouteRepository
import com.shp.tripvision.navigation.RouteDetailRoute
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import javax.inject.Inject

data class RouteDetailUiState(
    val isLoading: Boolean = true,
    val route: Route? = null,
)

@HiltViewModel
class RouteDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    repository: RouteRepository
) : ViewModel() {
    private val routeId = savedStateHandle.toRoute<RouteDetailRoute>().routeId

    val uiState: StateFlow<RouteDetailUiState> = repository.getRoute(routeId)
        .map { route -> RouteDetailUiState(isLoading = false, route = route) }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = RouteDetailUiState()
        )
}