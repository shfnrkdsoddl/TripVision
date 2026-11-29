package com.shp.tripvision.ui.routelist

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.repository.FakeRouteRepository
import com.shp.tripvision.data.repository.RouteRepository
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn

data class RouteListUiState(
    val isLoading: Boolean = true,
    val routes: List<Route> = emptyList(),
)

class RouteListViewModel(repository: RouteRepository) : ViewModel() {
    val uiState: StateFlow<RouteListUiState> = repository.getRoutes()
        .map { routes -> RouteListUiState(isLoading = false, routes = routes) }
        .stateIn(
            scope = viewModelScope,
            started = SharingStarted.WhileSubscribed(5_000),
            initialValue = RouteListUiState(),
        )

    companion object {
        val Factory = viewModelFactory {
            initializer { RouteListViewModel(FakeRouteRepository()) }
        }
    }
}