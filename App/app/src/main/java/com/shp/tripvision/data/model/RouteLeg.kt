package com.shp.tripvision.data.model

import java.time.LocalDateTime

//하루 안의 구간 하나. 서버 /route/legs의 결과 (12-13 결정 8). 30일이 지나면 "오래된 정보"(12-14 U4).
data class RouteLeg(
    val order: Int,
    val fromKey: String,             // 장소 contentId 또는 출발지 id
    val toKey: String,
    val mode: TravelMode,
    val requestedMode: TravelMode?,  // 사용자가 고른 수단 (null = 자동)
    val minutes: Double,
    val meters: Int,
    val walkMinutes: Double,
    val walkMeters: Int,
    val transitStatus: String,
    val fetchedAt: LocalDateTime,
    val transitStale: Boolean,
    val path: List<GeoPoint>,
    val transit: Transit?,
)