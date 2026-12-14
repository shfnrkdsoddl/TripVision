package com.shp.tripvision.data.local

import kotlinx.serialization.Serializable

//route_legs의 JSON 열에 저장하는 모양. 서버 /route/legs 응답의 일부와 같다.
@Serializable
data class LegPoint(val lat: Double, val lon: Double)

@Serializable
data class TransitJson(
    val minutes: Double,
    val meters: Int,
    val transfers: Int,
    val fare: Int?,
    val steps: List<TransitStepJson>
)

@Serializable
data class TransitStepJson(
    val type: String,            // BUS / SUBWAY
    val minutes: Double,
    val meters: Int,
    val guidance: String,
    val vehicles: List<String>,
    val stops: Int
)