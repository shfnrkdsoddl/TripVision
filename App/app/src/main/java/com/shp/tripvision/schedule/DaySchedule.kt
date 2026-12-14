package com.shp.tripvision.schedule

import com.shp.tripvision.data.model.RouteDay
import java.time.Duration
import java.time.LocalDateTime
import kotlin.math.ceil

/*
 * 하루의 시각 계산 (12-13 결정 5-①, 12-14 결정 4-1·4-2)
 * 출발 시각 → (구간) → 장소 도착 → (머무는 시간) → (구간) → … → 도착지 도착.
 * 화면·저장과 무관한 규칙이라 순수 함수로 두고 PC 단위 테스트로 확인한다.
 */

/** 구간 이동 시간(서버의 소수 분)을 정수 분으로: 올림. 화면의 "도보 13분"과 계산된 시각이 정확히 맞는다 (R1) */

fun legMinutes(minutes: Double): Long = ceil(minutes - 1e-9).toLong().coerceAtLeast(0)

data class DaySchedule(
    val arrivals: List<LocalDateTime>, //장소마다 도착 시간(stops 순서)
    val endArrival: LocalDateTime,
    val deadline: LocalDateTime?
) {
    /** 마감보다 늦으면 넘친 시간, 아니면 null */
    val overDeadline: Duration?
        get() = deadline?.let { Duration.between(it, endArrival) }?.takeIf { it > Duration.ZERO }

}

/**
 * 하루의 시각을 계산한다. 계산할 수 없으면 null:
 * 출발지·도착지·출발 시각이 없거나, 구간 수가 "장소 수 + 1"이 아닐 때(구간을 아직 받지 않음).
 */
fun computeSchedule(day: RouteDay): DaySchedule? {
    val departAt = day.departAt ?: return null
    if (day.start == null || day.end == null) return null
    if (day.legs.size != day.stops.size + 1) return null

    var t = day.date.atTime(departAt)
    val arrivals = day.stops.mapIndexed { i, stop ->
        t = t.plusMinutes(legMinutes(day.legs[i].minutes))
        val arrival = t
        t = t.plusMinutes(stop.stayMinutes.toLong())
        arrival
    }
    t = t.plusMinutes(legMinutes(day.legs.last().minutes))
    return DaySchedule(arrivals, t, day.deadline?.let { day.date.atTime(it) })
}

/** 계산 결과를 하루에 적용한다: 장소의 visitAt을 채우고 "계산 필요"를 끈다. 계산할 수 없으면 "계산 필요"로 둔다. */
fun RouteDay.withSchedule(): RouteDay {
    val schedule = computeSchedule(this) ?: return copy(needsCalc = true)
    return copy(
        stops = stops.mapIndexed { i, stop -> stop.copy(visitAt = schedule.arrivals[i]) },
        needsCalc = false,
    )
}