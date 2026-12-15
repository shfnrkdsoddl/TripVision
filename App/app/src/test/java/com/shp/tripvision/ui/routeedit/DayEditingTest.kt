package com.shp.tripvision.ui.routeedit

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate

class DayEditingTest {
    private val d1 = LocalDate.of(2026, 12, 20)
    private val hotel = Endpoint("lodging:1", "숙소", EndpointKind.LODGING, 35.1, 129.0)
    private val station = Endpoint("hub:busan_station", "부산역", EndpointKind.HUB, 35.11, 129.04)

    private fun place(id: Long) = Place("c$id", "장소$id", PlaceType.ATTRACTION, 35.1, 129.0, null, null)

    //날마다 장소 id 목록 → 하루 목록 (계산을 마친 상태로 시작)
    private fun days(vararg stopIds: List<Long>): List<RouteDay> = stopIds.mapIndexed { i, ids ->
        val date = d1.plusDays(i.toLong())
        RouteDay(
            date = date,
            departAt = DEFAULT_DEPART,
            stops = ids.mapIndexed { order, id -> RouteStop(id, order, date.atTime(10, 0), place(id)) },
            needsCalc = false,
        )
    }

    private fun List<RouteDay>.ids() = map { day -> day.stops.map { it.id } }

    @Test
    fun 하루를_추가하면_다음_날짜이고_앞날_도착지가_출발지가_된다() {
        val added = days(listOf(1)).setEnd(d1, hotel).addDay()
        assertEquals(d1.plusDays(1), added[1].date)
        assertEquals(hotel, added[1].start)
    }

    @Test
    fun 가운데_날을_지우면_뒤의_날이_당겨지고_장소_날짜도_함께_옮겨진다() {
        val removed = days(listOf(1), listOf(2), listOf(3)).removeDay(d1.plusDays(1))
        assertEquals(listOf(d1, d1.plusDays(1)), removed.map { it.date })
        assertEquals(listOf(listOf(1L), listOf(3L)), removed.ids())
        assertEquals(d1.plusDays(1).atTime(10, 0), removed[1].stops[0].visitAt)
    }

    @Test
    fun 하루뿐이면_지우지_않는다() {
        assertEquals(1, days(listOf(1)).removeDay(d1).size)
    }

    @Test
    fun 시작일을_바꾸면_모든_날과_장소가_같은_일수만큼_옮겨진다() {
        val moved = days(listOf(1), listOf(2)).withStartDate(d1.plusDays(5))
        assertEquals(listOf(d1.plusDays(5), d1.plusDays(6)), moved.map { it.date })
        assertEquals(d1.plusDays(6).atTime(10, 0), moved[1].stops[0].visitAt)
    }

    @Test
    fun 장소를_추가하면_그날_맨_끝에_붙고_계산_필요() {
        val added = days(listOf(1), listOf(2)).addStop(d1, -1, place(9))
        assertEquals(listOf(listOf(1L, -1L), listOf(2L)), added.ids())
        assertEquals(1, added[0].stops[1].order)
        assertTrue(added[0].needsCalc)
        assertEquals(false, added[1].needsCalc)   // 다른 날은 그대로
    }

    @Test
    fun 다른_날로_옮기면_그날_맨_끝에_붙고_두_날_모두_계산_필요() {
        val moved = days(listOf(1, 2), listOf(3)).moveStopToDay(1, d1.plusDays(1))
        assertEquals(listOf(listOf(2L), listOf(3L, 1L)), moved.ids())
        assertEquals(listOf(0, 1), moved[1].stops.map { it.order })
        assertEquals(d1.plusDays(1), moved[1].stops[1].visitAt.toLocalDate())
        assertTrue(moved.all { it.needsCalc })
    }

    @Test
    fun 끌어서_순서_바꾸기는_같은_날_안에서만() {
        val start = days(listOf(1, 2), listOf(3))
        assertEquals(listOf(listOf(2L, 1L), listOf(3L)), start.moveStop(1, 2).ids())
        assertEquals(start, start.moveStop(1, 3))   // 다른 날 장소 위로는 옮기지 않는다
    }

    @Test
    fun 도착지를_정하면_비어_있는_다음_날_출발지만_채운다() {
        val start = days(listOf(1), listOf(2), listOf(3)).setStart(d1.plusDays(2), station)
        val set = start.setEnd(d1, hotel).setEnd(d1.plusDays(1), hotel)
        assertEquals(hotel, set[1].start)     // 비어 있어서 채운다
        assertEquals(station, set[2].start)   // 이미 정한 출발지는 그대로
    }
}
