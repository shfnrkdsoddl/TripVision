package com.shp.tripvision.navigation

import kotlinx.serialization.Serializable

@Serializable object RouteListRoute

@Serializable object SearchRoute

@Serializable object SettingsRoute

@Serializable data class RouteDetailRoute(val routeId: Long)

//알림에서 경로 상세를 바로 여는 주소. 실제 주소는 tripvision://route/{routeId}
const val ROUTE_DEEP_LINK = "tripvision://route"
@Serializable object RoutesTab

//편집과 장소 선택이 초안을 공유하는 그래프. routeId가 0이면 새 경로
@Serializable data class RouteEditGraph(val routeId: Long = 0)
@Serializable object RouteEditRoute

@Serializable object PlacePickerRoute

//출발지·도착지 고르기. 어느 날인지는 편집 ViewModel이 기억한다(장소 추가와 같은 방식)
@Serializable data class OriginPickerRoute(val isStart: Boolean)