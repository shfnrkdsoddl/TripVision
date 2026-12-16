package com.shp.tripvision.data.model

import kotlinx.serialization.Serializable

//route_legs의 JSON 열에 저장하는 모양. 서버 /route/legs 응답의 일부와 같다.
@Serializable
data class GeoPoint(val lat: Double, val lon: Double)

@Serializable
data class Transit(
    val minutes: Double,
    val meters: Int,
    val transfers: Int,
    val fare: Int?,
    val steps: List<TransitStep>
)

@Serializable
data class TransitStep(
    val type: String,            // BUS / SUBWAY / WALKING(환승 통로)
    val minutes: Double,
    val meters: Int,
    val guidance: String,
    val vehicles: List<String>,
    val stops: Int
)