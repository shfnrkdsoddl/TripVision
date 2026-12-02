package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Route
import kotlinx.coroutines.flow.Flow

interface RouteRepository {
    fun getRoutes(): Flow<List<Route>>

    //id가 0이면 새 경로로 저장하고, 저장된 id를 돌려준다
    suspend fun saveRoute(route: Route): Long

    fun getRoute(id: Long): Flow<Route?>
}