package com.shp.tripvision.data.remote

import retrofit2.http.Body
import retrofit2.http.POST


//비 예보
interface RouteAssistApi {
     @POST("weather/rain")
     suspend fun checkRain(@Body body: WeatherRequestDto): WeatherResponseDto

     @POST("recommend")
     suspend fun recommend(@Body body: RecommendRequestDto): RecommendResponseDto
}