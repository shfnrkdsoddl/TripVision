package com.shp.tripvision.data.model

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class RouteTest {
    private val date = LocalDate.of(2026, 12, 20)

    private fun stop(id: Long) = RouteStop(
        id, 0, date.atTime(10, 0), Place("c$id", "장소$id", PlaceType.ATTRACTION, 35.1, 129.0, null, null),
    )

    @Test
    fun 비_예보는_시각이_계산된_날의_장소만_확인한다() {
        val route = Route(
            id = 1, title = "부산",
            days = listOf(
                RouteDay(date, stops = listOf(stop(1), stop(2)), needsCalc = false),
                RouteDay(date.plusDays(1), stops = listOf(stop(3)), needsCalc = true),
            )
        )
        assertEquals(listOf(1L, 2L), route.calculatedStops.map { it.id })
        assertEquals(listOf(1L, 2L, 3L), route.allStops.map { it.id })   // 목록·지도는 모든 장소
    }

    @Test
    fun 모두_계산_필요면_확인할_장소가_없다() {
        val route = Route(1, "부산", listOf(RouteDay(date, stops = listOf(stop(1)), needsCalc = true)))
        assertTrue(route.calculatedStops.isEmpty())
    }
}
