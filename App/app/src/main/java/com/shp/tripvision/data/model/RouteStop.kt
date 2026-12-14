package com.shp.tripvision.data.model

import java.time.LocalDateTime

//장소 줄. 어느 날에 속하는지는 그 줄을 담은 RouteDay가 정한다.
//visitAt은 계산된 도착 시각이다. 그날 needsCalc = true면 의미가 없으므로 화면에 시각으로 보여 주지 않는다.
data class RouteStop(
    val id: Long,
    val order: Int,                  // 그날 안에서의 순서
    val visitAt: LocalDateTime,
    val place: Place,
    val stayMinutes: Int = 60,
)