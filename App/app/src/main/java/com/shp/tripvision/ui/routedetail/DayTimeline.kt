package com.shp.tripvision.ui.routedetail

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.TransitStep
import com.shp.tripvision.data.model.TravelMode
import com.shp.tripvision.schedule.computeSchedule
import com.shp.tripvision.schedule.isStale
import com.shp.tripvision.schedule.legMinutes
import com.shp.tripvision.ui.util.toTime
import java.time.LocalDateTime
import java.time.LocalTime
import java.util.Locale


/*
 * 상세 화면의 하루 타임라인 (12-13 결정 9, 12-16 7-1): 출발 줄 → (구간 → 장소)… → 구간 → 도착 줄.
 * 어떤 줄을 어떤 시각으로 그릴지는 화면과 무관한 규칙이라 순수 함수로 두고 PC 테스트로 확인한다.
 * "계산 필요"인 날은 시각과 구간 줄을 빼고(근거 없는 시각을 보여 주지 않는다), 장소 사이 길찾기만 남긴다.
 */
sealed interface TimelineRow {
    val key: String
}

data class EndpointRow(
    val endpoint: Endpoint,
    val isStart: Boolean,
    val time: LocalTime?,
    val deadline: LocalTime? = null,      // 도착 줄만: 마감
    val overdueMinutes: Long? = null,     // 도착 줄만: 마감보다 늦은 분
) : TimelineRow {
    override val key: String get() = if (isStart) "start" else "end"
}

data class LegRow(val leg: RouteLeg, val from: NamedPoint, val to: NamedPoint, val stale: Boolean = false) : TimelineRow {
    override val key: String get() = "leg-${leg.order}"
}

//directionsTo: 구간 줄이 없을 때(계산 전) 다음 장소로 가는 길찾기
data class StopRow(
    val number: Int,
    val stop: RouteStop,
    val time: LocalTime?,
    val directionsTo: NamedPoint?,
) : TimelineRow {
    override val key: String
        get() = "stop-${stop.id}"
}

fun timelineRows(day: RouteDay, now: LocalDateTime = LocalDateTime.now()): List<TimelineRow> {
    val schedule = if (day.needsCalc) null else computeSchedule(day)
    val start = day.start
    val end = day.end
    return buildList {
        if (start != null) add(
            EndpointRow(
                start,
                isStart = true,
                time = day.departAt.takeIf { schedule != null })
        )
        if (schedule != null && start != null && end != null) {
            //구간 i는 points[i] → points[i + 1] (출발지, 장소들, 도착지)
            val points =
                listOf(start.toNamedPoint()) + day.stops.map { it.place.toNamedPoint() } + end.toNamedPoint()
            day.stops.forEachIndexed { i, stop ->
                add(LegRow(day.legs[i], points[i], points[i + 1], stale = day.legs[i].isStale(now)))
                add(StopRow(i + 1, stop, schedule.arrivals[i].toLocalTime(), directionsTo = null))
            }
            add(LegRow(day.legs.last(), points[points.size - 2], points.last(), stale = day.legs.last().isStale(now)))
        } else {
            day.stops.forEachIndexed { i, stop ->
                val next = day.stops.getOrNull(i + 1)
                add(StopRow(i + 1, stop, time = null, directionsTo = next?.place?.toNamedPoint()))
            }
        }
        if (end != null) add(
            EndpointRow(
                end, isStart = false, time = schedule?.endArrival?.toLocalTime(),
                deadline = day.deadline, overdueMinutes = schedule?.overDeadline?.toMinutes(),
            )
        )
    }
}

/** 구간 한 줄 요약 (12-13 결정 9): "도보 9분 · 600m", "대중교통 66분 · 환승 1 · 1,550원". 분은 시각 계산과 같은 올림(R1) */
fun legSummary(leg: RouteLeg): String {
    val minutes = "${legMinutes(leg.minutes)}분"
    return when (leg.mode) {
        TravelMode.WALK -> "도보 $minutes · ${distanceText(leg.meters)}"
        TravelMode.TRANSIT -> listOfNotNull(
            "대중교통 $minutes",
            leg.transit?.transfers?.takeIf { it > 0 }?.let { "환승 $it" },
            leg.transit?.fare?.let { String.format(Locale.US, "%,d원", it) },
        ).joinToString(" · ")
    }
}

fun distanceText(meters: Int): String =
    if (meters < 1000) "${meters}m" else String.format(Locale.US, "%.1fkm", meters / 1000.0)

//지도의 출발·도착 핀. 같은 곳(부산역 → … → 부산역)이면 겹쳐 하나가 가려지지 않게 "출·도" 하나로 합친다
data class EndpointPin(val endpoint: Endpoint, val label: String)

fun endpointPins(start: Endpoint?, end: Endpoint?): List<EndpointPin> =
    if (start != null && end != null && start.id == end.id) {
        listOf(EndpointPin(start, "출·도"))
    } else {
        listOfNotNull(start?.let { EndpointPin(it, "출") }, end?.let { EndpointPin(it, "도") })
    }

/** 구간 시트의 안내: 대중교통을 쓰지 못한 이유, 오래된 정보 */
fun legStatusNote(leg: RouteLeg): String? = when {
    leg.mode == TravelMode.WALK && leg.transitStatus == "slower" -> "대중교통이 더 오래 걸려 도보로 계산했습니다."
    leg.mode == TravelMode.WALK && leg.transitStatus == "no_route" -> "대중교통 경로가 없어 도보로 계산했습니다."
    leg.mode == TravelMode.WALK && leg.transitStatus == "unavailable" -> "대중교통 정보를 받지 못해 도보로 계산했습니다."
    leg.transitStale -> "30일이 지난 대중교통 정보입니다."
    else -> null
}

/** 노선 단계 제목: "버스 일반 71외 1대 (…)", "지하철 1호선 (…)", "도보 동래동래역 환승"(환승 통로). guidance는 카카오 문구 그대로 */
fun stepTitle(step: TransitStep): String = when (step.type) {
    "SUBWAY" -> "지하철 ${step.guidance}"
    "WALKING" -> "도보 ${step.guidance}"
    else -> "버스 ${step.guidance}"
}

/** 노선 단계 설명: "16분 · 7정거장", 걷는 단계는 "6분 · 163m". 서버의 정류장 수는 타는 곳을 포함해서 1을 뺀다 */
fun stepDetail(step: TransitStep): String =
    if (step.type == "WALKING") {
        "${legMinutes(step.minutes)}분 · ${distanceText(step.meters)}"
    } else {
        listOfNotNull(
            "${legMinutes(step.minutes)}분",
            (step.stops - 1).takeIf { it > 0 }?.let { "${it}정거장" },
        ).joinToString(" · ")
    }

//지도 아래 안내 줄 (12-16 7-4)
sealed interface DayNotice
data object NeedsEndpoints : DayNotice                              // 출발지·도착지가 없다 → 편집에서
data object CalcFailed : DayNotice                                  // 출발지·도착지는 있는데 계산 전·실패 → 다시 계산
data class StaleLegs(val count: Int) : DayNotice                    // 30일 지난 대중교통 구간 → 다시 계산
data class Overdue(val deadline: LocalTime, val minutes: Long) : DayNotice

val DayNotice.canRecalculate: Boolean get() = this is CalcFailed || this is StaleLegs

fun dayNotices(day: RouteDay, now: LocalDateTime): List<DayNotice> {
    if (day.needsCalc) {
        return when {
            day.start == null || day.end == null -> if (day.stops.isEmpty()) emptyList() else listOf(NeedsEndpoints)
            else -> listOf(CalcFailed)
        }
    }
    val stale = day.legs.count { it.isStale(now) }
    val overdue = computeSchedule(day)?.overDeadline
    return listOfNotNull(
        overdue?.let { Overdue(day.deadline!!, it.toMinutes()) },
        StaleLegs(stale).takeIf { stale > 0 },
    )
}

fun noticeText(notice: DayNotice): String = when (notice) {
    NeedsEndpoints -> "편집에서 출발지·도착지를 정하면 시각을 계산합니다. 시각이 정해지면 비 예보를 확인합니다."
    CalcFailed -> "시각을 계산하지 못했습니다. 시각이 정해지면 비 예보를 확인합니다."
    is StaleLegs -> "대중교통 정보가 30일 넘게 지났습니다(${notice.count}구간). 노선이 바뀌었을 수 있습니다."
    is Overdue -> "도착이 마감 ${notice.deadline.toTime()}보다 ${notice.minutes}분 늦습니다."
}