package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.PlaceSearchResult
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.remote.PlaceApi
import com.shp.tripvision.data.remote.toPlace
import javax.inject.Inject

private const val SEARCH_LIMIT = 50

class RemotePlaceRepository @Inject constructor(
    private val api: PlaceApi
) : PlaceRepository {
    override suspend fun searchPlaces(query: String, type: PlaceType?):
            PlaceSearchResult {
        val response = api.searchPlaces(query = query, type = type?.id, limit = SEARCH_LIMIT, offset = 0)
        return PlaceSearchResult(
            total= response.total,
            places = response.items.mapNotNull { it.toPlace() }
        )
    }
}