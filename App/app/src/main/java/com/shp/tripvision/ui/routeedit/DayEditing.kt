package com.shp.tripvision.ui.routeedit

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import java.time.LocalDate
import java.time.LocalTime
import java.time.temporal.ChronoUnit

/*
 * 편집 화면의 하루 목록 바꾸기 (12-15: 한 목록에 날짜 섹션, 시작일 + 하루 추가/삭제, 장소 시트에서 다른 날로)
 * 날은 시작일부터 하루씩 이어진다(빈 날짜 없음). 바뀐 날은 needsCalc = true로 두고, 저장할 때 구간을 맞추고 시각을 계산한다(R3).
 * 화면과 무관한 규칙이라 순수 함수로 두고 PC 단위 테스트로 확인한다.
 */

val DEFAULT_DEPART: LocalTime = LocalTime.of(10, 0)

fun newDays(startDate: LocalDate): List<RouteDay> = listOf(RouteDay(date = startDate, departAt = DEFAULT_DEPART))

/** 시작일을 바꾸면 모든 날을 같은 일수만큼 옮긴다. 장소가 그대로라 구간도 그대로 쓴다. */
fun List<RouteDay>.withStartDate(date: LocalDate): List<RouteDay> =
    mapIndexed { i, day -> day.moveTo(date.plusDays(i.toLong())) }

/** 마지막 날 다음에 하루를 붙인다. 출발지는 앞날 도착지(S2). */
fun List<RouteDay>.addDay(): List<RouteDay> {
    val last = last()
    return this + RouteDay(date = last.date.plusDays(1), start = last.end, departAt = DEFAULT_DEPART)
}

/** 하루를 지운다(그날 장소도 함께). 뒤의 날은 하루씩 당겨진다. 하루뿐이면 지우지 않는다(Route.days는 비지 않는다). */
fun List<RouteDay>.removeDay(date: LocalDate): List<RouteDay> {
    if (size <= 1) return this
    val startDate = first().date
    return filterNot { it.date == date }.mapIndexed { i, day -> day.moveTo(startDate.plusDays(i.toLong())) }
}

fun List<RouteDay>.addStop(date: LocalDate, stopId: Long, place: Place): List<RouteDay> =
    updateDay(date) { day ->
        day.copy(stops = day.stops + RouteStop(
            id = stopId,
            order = day.stops.size,
            visitAt = date.atTime(day.departAt ?: DEFAULT_DEPART),   // 저장할 때 계산한 시각으로 바뀐다
            place = place,
        ))
    }

fun List<RouteDay>.removeStop(stopId: Long): List<RouteDay> {
    val day = dayOf(stopId) ?: return this
    return updateDay(day.date) { d -> d.copy(stops = d.stops.filterNot { it.id == stopId }) }
}

/** 같은 날 안에서 순서를 바꾼다. 다른 날의 장소 위로 옮기는 것은 무시한다(다른 날로는 moveStopToDay). */
fun List<RouteDay>.moveStop(fromId: Long, toId: Long): List<RouteDay> {
    val day = dayOf(fromId) ?: return this
    val from = day.stops.indexOfFirst { it.id == fromId }
    val to = day.stops.indexOfFirst { it.id == toId }
    if (to < 0 || from == to) return this
    return updateDay(day.date) { d -> d.copy(stops = d.stops.toMutableList().apply { add(to, removeAt(from)) }) }
}

/** 장소를 다른 날의 맨 끝으로 옮긴다 */
fun List<RouteDay>.moveStopToDay(stopId: Long, date: LocalDate): List<RouteDay> {
    val from = dayOf(stopId) ?: return this
    if (from.date == date || none { it.date == date }) return this
    val stop = from.stops.first { it.id == stopId }
    val moved = stop.copy(visitAt = date.atTime(stop.visitAt.toLocalTime()))
    return updateDay(from.date) { d -> d.copy(stops = d.stops.filterNot { it.id == stopId }) }
        .updateDay(date) { d -> d.copy(stops = d.stops + moved) }
}

fun List<RouteDay>.setStay(stopId: Long, minutes: Int): List<RouteDay> {
    val day = dayOf(stopId) ?: return this
    return updateDay(day.date) { d ->
        d.copy(stops = d.stops.map { if (it.id == stopId) it.copy(stayMinutes = minutes) else it })
    }
}

fun List<RouteDay>.setStart(date: LocalDate, endpoint: Endpoint?): List<RouteDay> =
    updateDay(date) { it.copy(start = endpoint) }

/** 도착지를 정한다. 다음 날 출발지가 비어 있으면 같은 곳으로 채운다(S2: 앞날 도착지가 다음 날 출발지 기본값). */
fun List<RouteDay>.setEnd(date: LocalDate, endpoint: Endpoint?): List<RouteDay> {
    val next = date.plusDays(1)
    val changed = updateDay(date) { it.copy(end = endpoint) }
    val fillNext = endpoint != null && changed.any { it.date == next && it.start == null }
    return if (fillNext) changed.setStart(next, endpoint) else changed
}

fun List<RouteDay>.setDepartAt(date: LocalDate, time: LocalTime): List<RouteDay> =
    updateDay(date) { it.copy(departAt = time) }

fun List<RouteDay>.setDeadline(date: LocalDate, time: LocalTime?): List<RouteDay> =
    updateDay(date) { it.copy(deadline = time) }

//날짜만 옮긴다. 장소의 visitAt도 같은 일수만큼. 구간·계산 상태는 그대로
private fun RouteDay.moveTo(newDate: LocalDate): RouteDay {
    val shift = ChronoUnit.DAYS.between(date, newDate)
    if (shift == 0L) return this
    return copy(date = newDate, stops = stops.map { it.copy(visitAt = it.visitAt.plusDays(shift)) })
}

private fun List<RouteDay>.dayOf(stopId: Long): RouteDay? = firstOrNull { d -> d.stops.any { it.id == stopId } }

//바뀐 날: 장소 순서를 다시 매기고 "계산 필요"로
private fun List<RouteDay>.updateDay(date: LocalDate, change: (RouteDay) -> RouteDay): List<RouteDay> =
    map { day ->
        if (day.date != date) day
        else change(day).let { d -> d.copy(stops = d.stops.mapIndexed { i, s -> s.copy(order = i) }, needsCalc = true) }
    }