package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.LegRequest
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.remote.LegInDto
import com.shp.tripvision.data.remote.LegsRequestDto
import com.shp.tripvision.data.remote.RoutingApi
import com.shp.tripvision.data.remote.toCode
import com.shp.tripvision.data.remote.toModel
import java.time.LocalDateTime
import javax.inject.Inject

private const val ORIGIN_LIMIT = 50
private const val LEGS_PER_REQUEST = 40      // 서버 /route/legs 최대 구간 수

class RemoteRoutingRepository @Inject constructor(
    private val api: RoutingApi
) : RoutingRepository {
    override suspend fun searchOrigins(query: String): List<Endpoint> =
        api.searchOrigins(query.trim(), ORIGIN_LIMIT).items.map { it.toModel() }

    override suspend fun computeLegs(requests: List<LegRequest>): List<RouteLeg> =
        requests.chunked(LEGS_PER_REQUEST).flatMap { chunk ->
            val response = api.computeLegs(
                LegsRequestDto(chunk.map { LegInDto(it.fromKey, it.toKey, it.requestedMode?.toCode()) })
            )
            val receivedAt = LocalDateTime.now()
            response.legs.zip(chunk) { dto, req -> dto.toModel(req.order, receivedAt) }
        }
}