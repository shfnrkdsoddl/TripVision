package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.RouteStop
import java.time.LocalDateTime

//비 예보 알림을 보낸 기록. 같은 장소에 같은 알림을 반복하지 않으려고 쓴다
interface RainAlertLog {
    //stops 중 아직 알리지 않은 장소 (같은 장소 줄·같은 장소·같은 방문 시각이면 알린 것으로 본다)
    suspend fun filterNotNotified(stops: List<RouteStop>) : List<RouteStop>

    suspend fun markNotified(stops: List<RouteStop>)

    //방문 시간이 지난 기록을 지운다.
    suspend fun deletePast(now: LocalDateTime)
}