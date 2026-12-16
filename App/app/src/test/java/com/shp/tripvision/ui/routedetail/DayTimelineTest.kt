package com.shp.tripvision.ui.routedetail

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.Transit
import com.shp.tripvision.data.model.TransitStep
import com.shp.tripvision.data.model.TravelMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.LocalTime

class DayTimelineTest {
    private val date = LocalDate.of(2026, 12, 20)
    private val station = Endpoint("hub:busan_station", "부산역", EndpointKind.HUB, 35.11, 129.04)
    private val hotel = Endpoint("lodging:1", "숙소", EndpointKind.LODGING, 35.1, 129.0)

    private fun stop(id: Long) = RouteStop(
        id, 0, date.atTime(10, 0), Place("c$id", "장소$id", PlaceType.ATTRACTION, 35.1, 129.0, null, null),
    )

    private fun leg(
        order: Int,
        minutes: Double,
        mode: TravelMode = TravelMode.WALK,
        meters: Int = 600,
        transit: Transit? = null,
    ) = RouteLeg(
        order, "a", "b", mode, null, minutes, meters, minutes, meters, "not_needed",
        date.atStartOfDay(), false, emptyList(), transit,
    )

    //부산역 09:00 → (10분) 장소1 (60분) → (20분) 장소2 (60분) → (5분) 부산역
    private val calculated = RouteDay(
        date = date,
        start = station,
        departAt = LocalTime.of(9, 0),
        stops = listOf(stop(1), stop(2)),
        end = station,
        legs = listOf(leg(0, 10.0), leg(1, 20.0), leg(2, 5.0)),
        needsCalc = false,
    )

    @Test
    fun 계산된_날은_출발_구간_장소_구간_장소_구간_도착_순서와_시각() {
        val rows = timelineRows(calculated)
        assertEquals(
            listOf("start", "leg-0", "stop-1", "leg-1", "stop-2", "leg-2", "end"),
            rows.map { it.key }
        )
        val times = rows.map {
            when (it) {
                is EndpointRow -> it.time
                is StopRow -> it.time
                is LegRow -> null
            }
        }
        assertEquals(
            listOf(LocalTime.of(9, 0), null, LocalTime.of(9, 10), null, LocalTime.of(10, 30), null, LocalTime.of(11, 35)),
            times
        )
    }

    @Test
    fun 구간_줄의_길찾기_끝점은_출발지_장소_도착지() {
        val legs = timelineRows(calculated).filterIsInstance<LegRow>()
        assertEquals(listOf("부산역", "장소1", "장소2"), legs.map { it.from.name })
        assertEquals(listOf("장소1", "장소2", "부산역"), legs.map { it.to.name })
    }

    @Test
    fun 계산_필요인_날은_시각과_구간_줄_없이_장소_사이_길찾기만() {
        val rows = timelineRows(calculated.copy(needsCalc = true))
        assertEquals(listOf("start", "stop-1", "stop-2", "end"), rows.map { it.key })
        val stops = rows.filterIsInstance<StopRow>()
        assertTrue(stops.all { it.time == null })
        assertEquals("장소2", stops[0].directionsTo?.name)
        assertNull(stops[1].directionsTo)
        assertTrue(rows.filterIsInstance<EndpointRow>().all { it.time == null })
    }

    @Test
    fun 출발지가_없으면_출발_줄도_없다() {
        val rows = timelineRows(calculated.copy(start = null, needsCalc = true))
        assertEquals(listOf("stop-1", "stop-2", "end"), rows.map { it.key })
    }

    @Test
    fun 구간_요약은_올림한_분과_거리_환승_요금() {
        assertEquals("도보 9분 · 600m", legSummary(leg(0, 8.6)))
        assertEquals("도보 30분 · 2.0km", legSummary(leg(0, 30.0, meters = 1980)))
        val transit = Transit(minutes = 65.5, meters = 12000, transfers = 1, fare = 1550, steps = emptyList())
        assertEquals(
            "대중교통 66분 · 환승 1 · 1,550원",
            legSummary(leg(0, 65.5, TravelMode.TRANSIT, 12000, transit))
        )
        assertEquals(
            "대중교통 38분",
            legSummary(leg(0, 38.0, TravelMode.TRANSIT, 9000, transit.copy(transfers = 0, fare = null)))
        )
    }

    @Test
    fun 대중교통을_못_쓴_이유와_오래된_정보를_알린다() {
        fun walk(status: String) = leg(0, 30.0).copy(transitStatus = status)
        assertEquals("대중교통이 더 오래 걸려 도보로 계산했습니다.", legStatusNote(walk("slower")))
        assertEquals("대중교통 경로가 없어 도보로 계산했습니다.", legStatusNote(walk("no_route")))
        assertEquals("대중교통 정보를 받지 못해 도보로 계산했습니다.", legStatusNote(walk("unavailable")))
        assertNull(legStatusNote(walk("not_needed")))
        val transit = leg(0, 40.0, TravelMode.TRANSIT).copy(transitStatus = "used")
        assertNull(legStatusNote(transit))
        assertEquals("30일이 지난 대중교통 정보입니다.", legStatusNote(transit.copy(transitStale = true)))
    }

    @Test
    fun 노선_단계는_종류와_안내_문구_그리고_분과_정거장() {
        val bus = TransitStep("BUS", 15.2, 4000, "일반 71외 1대 (신동아시장 > 흰여울 문화마을)", listOf("71", "7"), 8)
        assertEquals("버스 일반 71외 1대 (신동아시장 > 흰여울 문화마을)", stepTitle(bus))
        assertEquals("16분 · 7정거장", stepDetail(bus))
        val subway = TransitStep("SUBWAY", 3.0, 1500, "1호선 (부산역 > 중앙)", listOf("1호선"), 1)
        assertEquals("지하철 1호선 (부산역 > 중앙)", stepTitle(subway))
        assertEquals("3분", stepDetail(subway))
    }

    @Test
    fun 환승_통로_걷기는_도보와_거리로() {
        //12-16 휴대폰에서 받은 실제 단계 (부산역 → 1934 기차 동래역, 1호선 → 4호선)
        val transfer = TransitStep("WALKING", 5.6, 163, "동래동래역 환승", emptyList(), 2)
        assertEquals("도보 동래동래역 환승", stepTitle(transfer))
        assertEquals("6분 · 163m", stepDetail(transfer))
    }

    private val now = date.atTime(8, 0)
    private val busFare = Transit(minutes = 20.0, meters = 5000, transfers = 0, fare = 1550, steps = emptyList())

    @Test
    fun 마감을_넘으면_도착_줄과_안내_줄에_늦은_분() {
        val late = calculated.copy(deadline = LocalTime.of(11, 0))   // 도착 11:35
        val end = timelineRows(late, now).last() as EndpointRow
        assertEquals(LocalTime.of(11, 0), end.deadline)
        assertEquals(35L, end.overdueMinutes)
        assertEquals(listOf(Overdue(LocalTime.of(11, 0), 35)), dayNotices(late, now))
        assertEquals("도착이 마감 11:00보다 35분 늦습니다.", noticeText(Overdue(LocalTime.of(11, 0), 35)))

        val inTime = calculated.copy(deadline = LocalTime.of(12, 0))
        assertNull((timelineRows(inTime, now).last() as EndpointRow).overdueMinutes)
        assertTrue(dayNotices(inTime, now).isEmpty())
    }

    @Test
    fun 오래된_대중교통_구간은_줄에_표시하고_다시_계산을_권한다() {
        val old = leg(1, 20.0, TravelMode.TRANSIT, 5000, busFare).copy(fetchedAt = now.minusDays(31))
        val day = calculated.copy(legs = listOf(leg(0, 10.0), old, leg(2, 5.0)))
        assertEquals(listOf(false, true, false), timelineRows(day, now).filterIsInstance<LegRow>().map { it.stale })
        val notices = dayNotices(day, now)
        assertEquals(listOf(StaleLegs(1)), notices)
        assertTrue(notices.single().canRecalculate)
    }

    @Test
    fun 계산_필요인_날의_안내() {
        assertEquals(listOf(CalcFailed), dayNotices(calculated.copy(needsCalc = true), now))
        assertTrue(CalcFailed.canRecalculate)
        assertEquals(listOf(NeedsEndpoints), dayNotices(calculated.copy(end = null, needsCalc = true), now))
        assertTrue(!NeedsEndpoints.canRecalculate)
        //출발지만 있고 장소도 없는 날(예: 2일차를 막 추가한 날)은 안내하지 않는다
        assertTrue(dayNotices(calculated.copy(stops = emptyList(), end = null, needsCalc = true), now).isEmpty())
    }

    @Test
    fun 출발과_도착이_같은_곳이면_핀_하나() {
        assertEquals(listOf("출·도"), endpointPins(station, station).map { it.label })
        assertEquals(listOf("출", "도"), endpointPins(hotel, station).map { it.label })
        assertEquals(listOf("도"), endpointPins(null, station).map { it.label })
        assertTrue(endpointPins(null, null).isEmpty())
    }
}
