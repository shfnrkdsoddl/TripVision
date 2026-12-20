package com.shp.tripvision.data.model

import java.time.LocalDate


//경로 = 날짜별 하루의 목록 (12-14 M-B). 하루는 "출발지 → 장소들 → 도착지".
//days는 비어 있지 않다(시작 날짜의 하루는 항상 있다). 저장소와 편집 화면이 이 규칙을 지킨다.
data class Route(
    val id: Long,
    val title: String,
    val days: List<RouteDay>,
) {
    init {
        require(days.isNotEmpty()) {"경로에 최소 하루는 있어야 한다."}
    }

    val startDate: LocalDate get() = days.first().date
    val endDate: LocalDate get() = days.last().date
    //모든 날의 장소를 순서대로 (목록 카드, 비 알림처럼 날짜를 가리지 않는 곳에서 쓴다)
    val allStops: List<RouteStop> get() = days.flatMap { it.stops }

    //비 예보를 확인할 장소: 시각이 계산된 날의 장소만 (12-20 결정). "계산 필요"인 날의 visitAt은 근거가 없다
    val calculatedStops: List<RouteStop> get() = days.filterNot { it.needsCalc }.flatMap { it.stops }
}