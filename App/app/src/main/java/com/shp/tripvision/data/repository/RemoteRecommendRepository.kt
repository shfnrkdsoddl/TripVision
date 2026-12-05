package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Recommendation
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.remote.RecommendRequestDto
import com.shp.tripvision.data.remote.RouteAssistApi
import com.shp.tripvision.data.remote.toDto
import com.shp.tripvision.data.remote.toModel
import javax.inject.Inject

class RemoteRecommendRepository @Inject constructor(
    private val api: RouteAssistApi
) : RecommendRepository {
    override suspend fun recommend(stops: List<RouteStop>, target: RouteStop): Recommendation =
        api.recommend(RecommendRequestDto(stops.map { it.toDto() }, target.id)).toModel()
}