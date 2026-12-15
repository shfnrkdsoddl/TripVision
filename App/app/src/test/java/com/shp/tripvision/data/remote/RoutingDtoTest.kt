package com.shp.tripvision.data.remote

import com.shp.tripvision.data.model.GeoPoint
import com.shp.tripvision.data.model.TravelMode
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.LocalDateTime
import java.time.ZoneId

class RoutingDtoTest {
    private val seoul = ZoneId.of("Asia/Seoul")
    private val receivedAt = LocalDateTime.of(2026, 12, 15, 10, 0)

    private fun dto(mode: String = "transit", requested: String? = null, fetchedAt: String? = null) = LegOutDto(
        fromId = "hub:busan_station", toId = "126", mode = mode, requestedMode = requested,
        minutes = 23.4, meters = 5120, path = listOf(listOf(35.1, 129.0), listOf(35.2, 129.1)),
        walk = WalkDto(70.0, 4700), transit = null, transitStatus = "used",
        transitFetchedAt = fetchedAt, transitStale = false,
    )

    @Test
    fun 대중교통을_받은_시각이_있으면_그_시각이_fetchedAt() {
        val leg = dto(fetchedAt = "2026-11-20T09:30:00+09:00").toModel(order = 2, receivedAt = receivedAt, zone = seoul)
        assertEquals(LocalDateTime.of(2026, 11, 20, 9, 30), leg.fetchedAt)
        assertEquals(2, leg.order)
    }

    @Test
    fun 대중교통을_안_받았으면_앱이_받은_시각이_fetchedAt() {
        val leg = dto(mode = "walk", fetchedAt = null).toModel(order = 0, receivedAt = receivedAt, zone = seoul)
        assertEquals(receivedAt, leg.fetchedAt)
    }

    @Test
    fun 경로_좌표는_위도_경도_순서이고_수단은_enum으로() {
        val leg = dto(mode = "walk", requested = "walk").toModel(order = 0, receivedAt = receivedAt, zone = seoul)
        assertEquals(listOf(GeoPoint(35.1, 129.0), GeoPoint(35.2, 129.1)), leg.path)
        assertEquals(TravelMode.WALK, leg.mode)
        assertEquals(TravelMode.WALK, leg.requestedMode)
        assertNull(dto(requested = null).toModel(0, receivedAt, seoul).requestedMode)
    }
}