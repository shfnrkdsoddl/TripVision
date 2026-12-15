package com.shp.tripvision.schedule

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.LegRequest
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.TravelMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalTime

class LegPlanningTest {
    private val date = LocalDate.of(2026, 12, 20)
    private val hotel = Endpoint("lodging:1", "숙소", EndpointKind.LODGING, 35.1, 129.0)

    private fun stop(id: String) =
        RouteStop(0, 0, date.atStartOfDay(), Place(id, id, PlaceType.ATTRACTION, 35.1, 129.0, null, null))

    private fun leg(order: Int, from: String, to: String, minutes: Double = 10.0, requested: TravelMode? = null) =
        RouteLeg(
            order, from, to, TravelMode.WALK, requested, minutes, 0, minutes, 0, "not_needed",
            date.atStartOfDay(), false, emptyList(), null,
        )

    private fun day(stops: List<String>, legs: List<RouteLeg>) =
        RouteDay(date, hotel, LocalTime.of(9, 0), stops.map(::stop), hotel, null, legs)

    @Test
    fun 장소를_끼워_넣으면_앞뒤_두_구간만_새로_묻는다() {
        val before = listOf(leg(0, "lodging:1", "A"), leg(1, "A", "C"), leg(2, "C", "lodging:1"))
        val plan = day(listOf("A", "B", "C"), before).planLegs()!!
        assertEquals(listOf(LegRequest(1, "A", "B", null), LegRequest(2, "B", "C", null)), plan.requests)
        assertEquals(listOf(0, 3), plan.reused.map { it.order })
    }

    @Test
    fun 바뀌지_않은_날은_묻지_않고_사용자가_고른_수단도_그대로() {
        val legs = listOf(leg(0, "lodging:1", "A"), leg(1, "A", "lodging:1", requested = TravelMode.TRANSIT))
        val plan = day(listOf("A"), legs).planLegs()!!
        assertTrue(plan.requests.isEmpty())
        assertEquals(TravelMode.TRANSIT, plan.reused[1].requestedMode)
    }

    @Test
    fun 출발지나_도착지가_없으면_계산할_수_없다() {
        assertNull(day(listOf("A"), emptyList()).copy(end = null).planLegs())
        assertNull(day(listOf("A"), emptyList()).copy(start = null).planLegs())
    }

    @Test
    fun 장소가_없는_날은_출발지에서_도착지로_한_구간() {
        val plan = day(emptyList(), emptyList()).planLegs()!!
        assertEquals(listOf(LegRequest(0, "lodging:1", "lodging:1", null)), plan.requests)
    }

    @Test
    fun 받은_구간과_합쳐_순서대로_놓고_시각을_계산한다() {
        val d = day(listOf("A", "B"), listOf(leg(0, "lodging:1", "A", 10.0)))
        val fetched = listOf(leg(1, "A", "B", 20.0), leg(2, "B", "lodging:1", 5.0))
        val done = d.withLegs(d.planLegs()!!, fetched)
        assertEquals(listOf(0, 1, 2), done.legs.map { it.order })
        assertFalse(done.needsCalc)
        assertEquals(listOf(date.atTime(9, 10), date.atTime(10, 30)), done.stops.map { it.visitAt })   // 9:00+10, 10:10(머묾 60)+20
    }
}
