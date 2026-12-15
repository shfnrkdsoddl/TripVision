package com.shp.tripvision.data.remote

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.GeoPoint
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.Transit
import com.shp.tripvision.data.model.TravelMode
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import java.time.LocalDateTime
import java.time.OffsetDateTime
import java.time.ZoneId

// ---- GET /origins ----
@Serializable
data class OriginSearchDto(
    val total: Int,
    val items: List<OriginDto>,
)

@Serializable
data class OriginDto(
    val id: String,
    val name: String,
    val kind: String,          // hub / lodging
    val category: String,
    val addr: String?,
    val lat: Double,
    val lon: Double,
)

fun OriginDto.toModel(): Endpoint = Endpoint(
    id = id, name = name, kind = if (kind == "hub") EndpointKind.HUB else EndpointKind.LODGING,
    lat = lat, lon = lon, category = category, addr = addr,
)

// ---- POST /route/legs ----
@Serializable
data class LegsRequestDto(val legs: List<LegInDto>)

@Serializable
data class LegInDto(
    @SerialName("from_id") val fromId: String,
    @SerialName("to_id") val toId: String,
    val mode: String?,         // walk / transit / null(자동)
)

@Serializable
data class LegsResponseDto(val legs: List<LegOutDto>)

@Serializable
data class WalkDto(val minutes: Double, val meters: Int)

@Serializable
data class LegOutDto(
    @SerialName("from_id") val fromId: String,
    @SerialName("to_id") val toId: String,
    val mode: String,
    @SerialName("requested_mode") val requestedMode: String?,
    val minutes: Double,
    val meters: Int,
    val path: List<List<Double>>,                       // [[위도, 경도], …]
    val walk: WalkDto,
    val transit: Transit?,
    @SerialName("transit_status") val transitStatus: String,
    @SerialName("transit_fetched_at") val transitFetchedAt: String?,   // "2026-12-14T10:20:30+09:00" (서버는 KST)
    @SerialName("transit_stale") val transitStale: Boolean,
)

fun TravelMode.toCode(): String = name.lowercase()
fun String.toTravelMode(): TravelMode = if (this == "transit") TravelMode.TRANSIT else TravelMode.WALK

//fetchedAt = 정보가 만들어진 시각 (12-15 결정). 서버가 대중교통을 받았으면(캐시면 처음 받은 시각) 그 시각, 아니면 앱이 받은 시각.
fun LegOutDto.toModel(order: Int, receivedAt: LocalDateTime, zone: ZoneId = ZoneId.systemDefault()): RouteLeg =
    RouteLeg(
        order = order,
        fromKey = fromId,
        toKey = toId,
        mode = mode.toTravelMode(),
        requestedMode = requestedMode?.toTravelMode(),
        minutes = minutes,
        meters = meters,
        walkMinutes = walk.minutes,
        walkMeters = walk.meters,
        transitStatus = transitStatus,
        fetchedAt = transitFetchedAt
            ?.let { OffsetDateTime.parse(it).atZoneSameInstant(zone).toLocalDateTime() }
            ?: receivedAt,
        transitStale = transitStale,
        path = path.map { GeoPoint(lat = it[0], lon = it[1]) },
        transit = transit,
    )