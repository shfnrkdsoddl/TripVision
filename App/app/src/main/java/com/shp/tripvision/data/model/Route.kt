package com.shp.tripvision.data.model

import java.time.LocalDate

data class Route(
    val id: Long,
    val title: String,
    val startDate: LocalDate,
    val stops: List<RouteStop>
)
