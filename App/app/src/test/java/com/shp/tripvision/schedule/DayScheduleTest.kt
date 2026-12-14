package com.shp.tripvision.schedule

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.TravelMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Duration
import java.time.LocalDate
import java.time.LocalTime

class DayScheduleTest {
    private val date = LocalDate.of(2026, 12, 20)
    private val hotel = Endpoint("lodging:1", "숙소", EndpointKind.LODGING, 35.1, 129.0)

    private fun stop(id: Long, stay: Int) = RouteStop(
        id, 0, date.atStartOfDay(), Place("c$id", "장소$id", PlaceType.ATTRACTION, 35.1, 129.0, null, null), stay,
    )

    private fun leg(order: Int, minutes: Double) = RouteLeg(
        order, "a", "b", TravelMode.WALK, null, minutes, 0, minutes, 0, "not_needed",
        date.atStartOfDay(), false, emptyList(), null,
    )

    private fun day(depart: String?, stays: List<Int>, legs: List<Double>, deadline: String? = null) = RouteDay(
        date = date,
        start = hotel,
        departAt = depart?.let(LocalTime::parse),
        stops = stays.mapIndexed { i, s -> stop(i + 1L, s) },
        end = hotel,
        deadline = deadline?.let(LocalTime::parse),
        legs = legs.mapIndexed { i, m -> leg(i, m) },
    )

    @Test
    fun 이동_시간은_올림하고_정수는_그대로() {
        assertEquals(13L, legMinutes(12.4))
        assertEquals(12L, legMinutes(12.0))
        assertEquals(12L, legMinutes(12.0000000001))   // 소수 계산 오차
        assertEquals(0L, legMinutes(0.0))
    }

    @Test
    fun 출발_시각에_이동과_머무는_시간을_차례로_더한다() {
        val s = computeSchedule(day("09:30", stays = listOf(60, 90), legs = listOf(12.4, 18.7, 5.0)))!!
        assertEquals(listOf(date.atTime(9, 43), date.atTime(11, 2)), s.arrivals)   // 09:30+13, 10:43+19
        assertEquals(date.atTime(12, 37), s.endArrival)                            // 11:02+90+5
    }

    @Test
    fun 마감을_넘으면_넘친_시간을_알려_준다() {
        assertEquals(Duration.ofMinutes(7), computeSchedule(day("09:30", listOf(60, 90), listOf(12.4, 18.7, 5.0), "12:30"))!!.overDeadline)
        assertNull(computeSchedule(day("09:30", listOf(60, 90), listOf(12.4, 18.7, 5.0), "13:00"))!!.overDeadline)
    }

    @Test
    fun 자정을_넘기면_다음_날_시각이_된다() {
        val s = computeSchedule(day("23:00", stays = listOf(60), legs = listOf(30.0, 40.0)))!!
        assertEquals(date.atTime(23, 30), s.arrivals[0])
        assertEquals(date.plusDays(1).atTime(1, 10), s.endArrival)
    }

    @Test
    fun 장소가_없으면_출발지에서_도착지로_바로() {
        assertEquals(date.atTime(10, 20), computeSchedule(day("10:00", emptyList(), listOf(20.0)))!!.endArrival)
    }

    @Test
    fun 계산할_수_없으면_null이고_적용하면_계산_필요() {
        assertNull(computeSchedule(day(null, listOf(60), listOf(10.0, 10.0))))        // 출발 시각 없음
        assertNull(computeSchedule(day("09:00", listOf(60), listOf(10.0))))            // 구간이 모자람
        assertNull(computeSchedule(day("09:00", listOf(60), listOf(10.0, 10.0)).copy(start = null)))
        assertTrue(day(null, listOf(60), listOf(10.0, 10.0)).copy(needsCalc = false).withSchedule().needsCalc)
    }

    @Test
    fun 적용하면_장소_시각을_채우고_계산_필요를_끈다() {
        val applied = day("09:30", listOf(60, 90), listOf(12.4, 18.7, 5.0)).withSchedule()
        assertEquals(listOf(date.atTime(9, 43), date.atTime(11, 2)), applied.stops.map { it.visitAt })
        assertEquals(false, applied.needsCalc)
    }
}