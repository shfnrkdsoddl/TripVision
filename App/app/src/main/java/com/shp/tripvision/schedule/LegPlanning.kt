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