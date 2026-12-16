package com.shp.tripvision.schedule

import com.shp.tripvision.data.model.LegRequest
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg


/*
 * 구간 맞추기 (12-13 결정 5-④, R3): 그날 필요한 구간 중 이미 가진 것(같은 출발·도착)은 다시 쓰고 나머지만 서버에 묻는다.
 * 위치가 아니라 출발·도착 쌍으로 비교해서, 장소 하나를 끼워 넣으면 앞뒤 두 구간만 새로 받는다.
 * 다시 쓰는 구간은 사용자가 고른 수단(requestedMode)도 그대로다(5-③).
 */

/** 그날 필요한 구간의 (출발 id, 도착 id). 출발지나 도착지가 없으면 계산할 수 없어 null */
fun RouteDay.legKeys(): List<Pair<String, String>>? {
    val start = start ?: return null
    val end = end ?: return null
    return (listOf(start.id) + stops.map { it.place.contentId } + end.id).zipWithNext()
}

data class LegPlan(
    val reused: List<RouteLeg>,         // 그대로 쓰는 구간 (order는 새 위치)
    val requests: List<LegRequest>,     // 서버에 물을 구간
)

fun RouteDay.planLegs(): LegPlan? {
    val keys = legKeys() ?: return null
    val known = legs.associateBy { it.fromKey to it.toKey }
    val reused = mutableListOf<RouteLeg>()
    val requests = mutableListOf<LegRequest>()
    keys.forEachIndexed { i, (from, to) ->
        val leg = known[from to to]
        if (leg != null) reused += leg.copy(order = i)
        else requests += LegRequest(order = i, fromKey = from, toKey = to, requestedMode = null)
    }
    return LegPlan(reused, requests)
}

/** 다시 쓰는 구간과 새로 받은 구간을 순서대로 합치고 시각을 계산한다 */
fun RouteDay.withLegs(plan: LegPlan, fetched: List<RouteLeg>): RouteDay =
    copy(legs = (plan.reused + fetched).sortedBy { it.order }).withSchedule()

/**
 * 여러 날의 요청을 한 번에 보내고 받은 결과(요청 순서 그대로)를 날마다 나눠 붙인다.
 * plans[i]가 null인 날(출발지·도착지 없음)은 계산할 수 없어 "계산 필요"로 둔다.
 */
fun applyFetchedLegs(days: List<RouteDay>, plans: List<LegPlan?>, fetched: List<RouteLeg>): List<RouteDay> {
    var next = 0
    return days.mapIndexed { i, day ->
        val plan = plans[i] ?: return@mapIndexed day.copy(needsCalc = true)
        val mine = fetched.subList(next, next + plan.requests.size)
        next += plan.requests.size
        day.withLegs(plan, mine)
    }
}

/** 구간 하나를 바꿔 끼우고(수단 바꾸기, 7-2) 시각을 다시 계산한다. 같은 순서(order)의 구간을 바꾼다 */
fun RouteDay.withReplacedLeg(leg: RouteLeg): RouteDay =
    copy(legs = legs.map { if (it.order == leg.order) leg else it }).withSchedule()