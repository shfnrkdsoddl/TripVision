package com.shp.tripvision.data.model

//구간 하나 계산 요청. order는 그 날 안의 구간 순서(0 = 출발지 → 첫 장소)라 결과 RouteLeg에 그대로 들어간다.
data class LegRequest(
    val order: Int,
    val fromKey: String,              // 장소 contentId 또는 출발지 id(hub:…, lodging:…)
    val toKey: String,
    val requestedMode: TravelMode?,   // null = 자동 (도보 15분 이하면 도보, 넘으면 대중교통)
)