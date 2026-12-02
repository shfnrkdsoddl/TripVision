package com.shp.tripvision.data.model

// total은 전체 건수, places는 그 중 받아온 장소
data class PlaceSearchResult(
    val total: Int,
    val places: List<Place>
)