package com.shp.tripvision.ui.routeedit

import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalDateTime

class ToDaysTest {
    private val d1 = LocalDate.of(2026, 12, 20)
    private val d2 = d1.plusDays(1)

    private fun stop(id: Long, at: LocalDateTime) =
        RouteStop(id, 0, at, Place("c$id", "장소$id", PlaceType.ATTRACTION, 35.1, 129.0, null, null))

    @Test
    fun 장소를_날짜별로_묶고_그날_순서를_다시_매긴다() {
        val days = toDays(d1, listOf(stop(2, d2.atTime(10, 0)), stop(1, d1.atTime(15, 0)), stop(3, d1.atTime(9, 0))), emptyList())
        assertEquals(listOf(d1, d2), days.map { it.date })
        assertEquals(listOf(3L, 1L), days[0].stops.map { it.id })
        assertEquals(listOf(0, 1), days[0].stops.map { it.order })
    }

    @Test
    fun 장소가_없어도_시작일의_하루는_있다() {
        assertEquals(listOf(d1), toDays(d1, emptyList(), emptyList()).map { it.date })
    }

    @Test
    fun 장소가_그대로면_하루_정보를_유지하고_바뀌면_계산_필요() {
        val a = stop(1, d1.atTime(10, 0))
        val before = listOf(RouteDay(date = d1, stops = listOf(a), needsCalc = false))
        assertEquals(false, toDays(d1, listOf(a), before)[0].needsCalc)
        assertTrue(toDays(d1, listOf(a, stop(2, d1.atTime(12, 0))), before)[0].needsCalc)
    }
}