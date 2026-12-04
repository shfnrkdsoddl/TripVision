package com.shp.tripvision.data.local

import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteStop

fun RouteWithStops.toModel(): Route = Route(
    id = route.id,
    title = route.title,
    startDate = route.startDate,
    stops = stops.sortedBy { it.stopOrder }.map { it.toModel() },
)

fun RouteStopEntity.toModel(): RouteStop = RouteStop(
    id = id,
    order = stopOrder,
    visitAt = visitAt,
    place = Place(
        contentId = place.contentId,
        title = place.title,
        contentType = place.contentType,
        lat = place.lat,
        lon = place.lon,
        addr = place.addr,
        image = place.image,
    )
)

fun Route.toEntity(): RouteEntity = RouteEntity(id = id, title = title, startDate = startDate)

fun RouteStop.toEntity(routeId: Long): RouteStopEntity = RouteStopEntity(
    id = id,
    routeId = routeId,
    stopOrder = order,
    visitAt = visitAt,
    place = PlaceColumns(
        contentId = place.contentId,
        title = place.title,
        contentType = place.contentType,
        lat = place.lat,
        lon = place.lon,
        addr = place.addr,
        image = place.image,
    ),
)