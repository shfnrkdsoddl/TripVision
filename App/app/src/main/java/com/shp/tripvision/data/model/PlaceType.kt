package com.shp.tripvision.data.model

enum class PlaceType(val id: Int, val label: String) {
    ATTRACTION(12, "관광지"),
    CULTURE(14, "문화시설"),
    FESTIVAL(15, "축제공연행사"),
    COURSE(25, "여행코스"),
    LEISURE(28, "레포츠"),
    LODGING(32, "숙박"),
    SHOPPING(38, "쇼핑"),
    RESTAURANT(39, "음식점");

    companion object {
        fun fromId(id: Int): PlaceType? = entries.find { it.id == id }
    }
}