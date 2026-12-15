package com.shp.tripvision.data.remote

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Query

//이동 계산: 하루의 출발지·도착지 후보, 구간 이동 시간·경로 (12-13 결정 6·8)
interface RoutingApi {
    @GET("origins")
    suspend fun searchOrigins(
        @Query("q") query: String,
        @Query("limit") limit: Int,
    ): OriginSearchDto

    //422: 서버에 없는 장소, 429: 요청 한도, 502: 도보 경로 엔진 실패 → HttpException
    @POST("route/legs")
    suspend fun computeLegs(@Body body: LegsRequestDto): LegsResponseDto
}