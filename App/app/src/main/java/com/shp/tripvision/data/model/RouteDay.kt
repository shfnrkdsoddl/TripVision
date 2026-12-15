package com.shp.tripvision.data.model

import java.time.LocalDate
import java.time.LocalTime

//경로의 하루 (12-13 결정 5-①, S2). legs는 출발지→첫 장소, 장소→장소, …, 마지막 장소→도착지 순서.
//needsCalc = true면 출발지·도착지·출발 시각이 없거나 계산 전·실패라, 장소의 visitAt을 시각으로 보여 주지 않는다.
data class RouteDay(
    val date: LocalDate,
    val start: Endpoint? = null,
    val departAt: LocalTime? = null,
    val stops: List<RouteStop> = emptyList(),
    val end: Endpoint? = null,
    val deadline: LocalTime? = null,
    val legs: List<RouteLeg> = emptyList(),
    val needsCalc: Boolean = true,
)

//하루의 출발지·도착지 (서버 /origins의 항목: 교통 거점 또는 숙소)
data class Endpoint(
    val id: String,
    val name: String,
    val kind: EndpointKind,
    val lat: Double,
    val lon: Double,
    val category: String? = null,   // 기차역, 공항, 일반호텔 … (서버 /origins의 category)
    val addr: String? = null,       // 숙소 주소 (거점은 없음)
)

enum class EndpointKind { HUB, LODGING }