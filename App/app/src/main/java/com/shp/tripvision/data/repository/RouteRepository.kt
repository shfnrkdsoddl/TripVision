package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Route
import kotlinx.coroutines.flow.Flow

interface RouteRepository {
    fun getRoutes(): Flow<List<Route>>
    suspend fun saveRoute(route: Route)

    fun getRoute(id: Long): Flow<Route?>
}