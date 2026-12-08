package com.shp.tripvision.data.local

import androidx.room.Entity
import java.time.LocalDateTime

//비 예보 알림을 보낸 기록. 같은 장소 줄 + 같은 장소 + 같은 방문 시각이면 다시 알리지 않는다 (12-08 결정)
//route_stops와 외래 키로 묶지 않는다: replaceRoute가 저장할 때마다 장소 줄을 지우고 다시 넣어서,
//CASCADE를 걸면 경로를 저장할 때마다 이 기록이 지워져 같은 알림이 다시 온다.
@Entity(tableName = "notified_rain", primaryKeys = ["stopId", "contentId", "visitAt"])
data class NotifiedRainEntity(
    val stopId: Long,
    val contentId: String,
    val visitAt: LocalDateTime,
    val notifiedAt: LocalDateTime
)