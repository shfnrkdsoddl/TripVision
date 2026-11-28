package com.shp.tripvision.data.model

data class Place(
    val contentId: String,
    val title: String,
    val contentType: PlaceType,
    val lat: Double,
    val lon: Double,
    val addr: String?,
    val image: String?
)
