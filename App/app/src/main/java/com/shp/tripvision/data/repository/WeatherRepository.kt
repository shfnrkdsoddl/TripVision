package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather

interface WeatherRepository {
    //장소별 비 예보
    suspend fun checkRain(stops: List<RouteStop>): Map<Long, StopWeather>
}