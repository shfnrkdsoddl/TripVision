package com.shp.tripvision.data.model

import java.time.LocalDateTime

data class RouteStop(
    val id: Long,
    val order: Int,
    val visitAt: LocalDateTime,
    val place: Place
)
