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
            var nextStopId = (current.flatMap { it.allStops }.maxOfOrNull { it.id } ?: 0L) + 1
            //편집 중 임시 id(0 이하)인 장소에 새 번호를 매긴다 (Room과 같은 규칙)
            val days = route.days.map { day ->
                day.copy(stops = day.stops.map { if (it.id > 0) it else it.copy(id = nextStopId++) })
            }
            if (route.id == 0L) {
                savedId = (current.maxOfOrNull { it.id } ?: 0L) + 1
                current + route.copy(id = savedId, days = days)
            } else {
                current.map { if (it.id == route.id) route.copy(days = days) else it }
            }
        }
        return savedId
    }

    override fun getRoute(id: Long): Flow<Route?> =
        routes
            .map { list -> list.find { it.id == id } }
            .distinctUntilChanged()
}


