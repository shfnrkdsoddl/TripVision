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