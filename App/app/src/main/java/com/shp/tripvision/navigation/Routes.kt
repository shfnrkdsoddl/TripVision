package com.shp.tripvision.navigation

import kotlinx.serialization.Serializable

@Serializable object RouteListRoute

@Serializable object SearchRoute

@Serializable object SettingsRoute

@Serializable data class RouteDetailRoute(val routeId: Long)

@Serializable object RoutesTab

@Serializable object RouteEditRoute