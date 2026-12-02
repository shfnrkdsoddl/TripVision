package com.shp.tripvision.data.remote

import retrofit2.http.GET
import retrofit2.http.Query

interface PlaceApi {
    @GET("places")
    suspend fun searchPlaces(
        @Query("q") query: String,
        @Query("type") type: Int?,
        @Query("limit") limit: Int,
        @Query("offset") offset: Int
    ): PlaceSearchDto
}