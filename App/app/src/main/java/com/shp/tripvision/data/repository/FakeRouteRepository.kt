package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Route
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import javax.inject.Inject


class FakeRouteRepository @Inject constructor() : RouteRepository {

    private val routes = MutableStateFlow(SampleRoutes.all)

    override fun getRoutes(): Flow<List<Route>> = routes.asStateFlow()

    override suspend fun saveRoute(route: Route): Long {
        var savedId = route.id
        routes.update { current ->
            var nextStopId = (current.flatMap { it.stops }.maxOfOrNull { it.id } ?: 0L) + 1
            val stops = route.stops.map { if (it.id > 0) it else it.copy(id = nextStopId++) }
            if (route.id == 0L) {
                savedId = (current.maxOfOrNull { it.id } ?: 0L) + 1
                current + route.copy(id = savedId, stops = stops)
            } else {
                current.map { if (it.id == route.id) route.copy(stops = stops) else it }
            }
        }
        return savedId
    }

    override fun getRoute(id: Long): Flow<Route?> =
        routes
            .map { list -> list.find { it.id == id } }
            .distinctUntilChanged()
}


