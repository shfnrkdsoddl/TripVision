package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.PlaceSearchResult
import com.shp.tripvision.data.model.PlaceType

interface PlaceRepository {
    suspend fun searchPlaces(query: String, type: PlaceType? = null): PlaceSearchResult
}