package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.LegRequest
import com.shp.tripvision.data.model.RouteLeg

interface RoutingRepository {
    //빈 검색어면 교통 거점 8곳, 아니면 거점이 먼저, 그다음 숙소
    suspend fun searchOrigins(query: String): List<Endpoint>

    //요청과 같은 순서로 돌려준다. 바뀐 구간만 골라 보내는 일(R3)은 부르는 쪽이 한다.
    suspend fun computeLegs(requests: List<LegRequest>): List<RouteLeg>
}