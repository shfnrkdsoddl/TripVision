package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Recommendation
import com.shp.tripvision.data.model.RouteStop

interface RecommendRepository {
    //경로 중 target을 대체할 장소. 서버가 LangGraph로 선택 및 검증한다.
    suspend fun recommend(stops: List<RouteStop>, target: RouteStop): Recommendation
}