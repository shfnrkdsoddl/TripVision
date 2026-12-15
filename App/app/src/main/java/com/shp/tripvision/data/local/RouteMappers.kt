package com.shp.tripvision.data.local

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.RouteStop

// ---- DB → 모델 ----

//날짜별로 장소·하루·구간을 모은다. 하루 행이 없는 날짜에 장소가 있으면(어긋난 데이터) 계산 필요한 하루로 보여 준다.
fun RouteWithDetails.toModel(): Route {
    val stopsByDate = stops.groupBy { it.dayDate }
    val legsByDate = legs.groupBy { it.date }
    val dayRows = days.associateBy { it.date }
    val dates = (dayRows.keys + stopsByDate.keys).sorted().ifEmpty { listOf(route.startDate) }

    return Route(
        id = route.id,
        title = route.title,
        days = dates.map { date ->
            val row = dayRows[date]
            RouteDay(
                date = date,
                start = row?.start?.toModel(),
                departAt = row?.departAt,
                stops = stopsByDate[date].orEmpty().sortedBy { it.stopOrder }.map { it.toModel() },
                end = row?.end?.toModel(),
                deadline = row?.deadline,
                legs = legsByDate[date].orEmpty().sortedBy { it.legOrder }.map { it.toModel() },
                needsCalc = row?.needsCalc ?: true,
            )
        },
    )
}

fun RouteStopEntity.toModel(): RouteStop = RouteStop(
    id = id,
    order = stopOrder,
    visitAt = visitAt,
    stayMinutes = stayMinutes,
    place = Place(
        contentId = place.contentId,
        title = place.title,
        contentType = place.contentType,
        lat = place.lat,
        lon = place.lon,
        addr = place.addr,
        image = place.image,
    ),
)

fun EndpointColumns.toModel(): Endpoint = Endpoint(
    id = id, name = name, kind = if (kind == "hub") EndpointKind.HUB else EndpointKind.LODGING, lat = lat, lon = lon,
    category = category, addr = addr,
)

fun RouteLegEntity.toModel(): RouteLeg = RouteLeg(
    order = legOrder, fromKey = fromKey, toKey = toKey, mode = mode, requestedMode = requestedMode,
    minutes = minutes, meters = meters, walkMinutes = walkMinutes, walkMeters = walkMeters,
    transitStatus = transitStatus, fetchedAt = fetchedAt, transitStale = transitStale,
    path = path, transit = transit,
)

// ---- 모델 → DB ----

//저장할 행 묶음. routeId는 DAO가 저장할 때 채운다.
data class RouteRows(
    val route: RouteEntity,
    val days: List<RouteDayEntity>,
    val stops: List<RouteStopEntity>,
    val legs: List<RouteLegEntity>,
)

fun Route.toRows(): RouteRows = RouteRows(
    route = RouteEntity(id = id, title = title, startDate = startDate),
    days = days.map { day ->
        RouteDayEntity(
            routeId = id, date = day.date, start = day.start?.toColumns(), departAt = day.departAt,
            end = day.end?.toColumns(), deadline = day.deadline, needsCalc = day.needsCalc,
        )
    },
    stops = days.flatMap { day -> day.stops.mapIndexed { i, stop -> stop.toEntity(id, day.date, i) } },
    legs = days.flatMap { day -> day.legs.map { it.toEntity(id, day.date) } },
)

fun RouteStop.toEntity(routeId: Long, date: java.time.LocalDate, order: Int): RouteStopEntity = RouteStopEntity(
    id = id,
    routeId = routeId,
    stopOrder = order,               // 그날 안의 순서로 다시 매긴다
    dayDate = date,
    visitAt = visitAt,
    stayMinutes = stayMinutes,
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

fun Endpoint.toColumns(): EndpointColumns = EndpointColumns(
    id = id, name = name, kind = if (kind == EndpointKind.HUB) "hub" else "lodging", lat = lat, lon = lon,
    category = category, addr = addr,
)

fun RouteLeg.toEntity(routeId: Long, date: java.time.LocalDate): RouteLegEntity = RouteLegEntity(
    routeId = routeId, date = date, legOrder = order, fromKey = fromKey, toKey = toKey, mode = mode,
    requestedMode = requestedMode, minutes = minutes, meters = meters, walkMinutes = walkMinutes,
    walkMeters = walkMeters, transitStatus = transitStatus, fetchedAt = fetchedAt, transitStale = transitStale,
    path = path, transit = transit,
)