package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.data.remote.RouteAssistApi
import com.shp.tripvision.data.remote.WeatherRequestDto
import com.shp.tripvision.data.remote.toDto
import com.shp.tripvision.data.remote.toModel
import javax.inject.Inject

class RemoteWeatherRepository @Inject constructor(
    private val api: RouteAssistApi
) : WeatherRepository {
    override suspend fun checkRain(stops: List<RouteStop>): Map<Long, StopWeather> {
        if(stops.isEmpty()) return emptyMap()
        val response = api.checkRain(WeatherRequestDto(stops.map { it.toDto() }))
        return response.stops.associate { it.stopId to it.toModel() }
    }
}