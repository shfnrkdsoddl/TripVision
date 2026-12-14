package com.shp.tripvision.data.repository

import com.shp.tripvision.data.local.RouteDao
import com.shp.tripvision.data.local.toModel
import com.shp.tripvision.data.local.toRows
import com.shp.tripvision.data.model.Route
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import javax.inject.Inject

class RoomRouteRepository @Inject constructor(
    private val dao: RouteDao
) : RouteRepository {
    override fun getRoutes(): Flow<List<Route>> =
        dao.observeRoutes().map { list -> list.map { it.toModel() } }

    override fun getRoute(id: Long): Flow<Route?> =
        dao.observeRoute(id).map { it?.toModel() }.distinctUntilChanged()

    override suspend fun saveRoute(route: Route): Long {
        val rows = route.toRows()
        return dao.replaceRoute(rows.route, rows.days, rows.stops, rows.legs)
    }
}
