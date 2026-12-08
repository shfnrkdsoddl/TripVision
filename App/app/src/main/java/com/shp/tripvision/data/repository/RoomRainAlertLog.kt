package com.shp.tripvision.data.repository

import com.shp.tripvision.data.local.NotifiedRainDao
import com.shp.tripvision.data.local.NotifiedRainEntity
import com.shp.tripvision.data.model.RouteStop
import java.time.LocalDateTime
import javax.inject.Inject

class RoomRainAlertLog @Inject constructor(
    private val dao: NotifiedRainDao
) : RainAlertLog {
    override suspend fun filterNotNotified(stops: List<RouteStop>): List<RouteStop> {
        if (stops.isEmpty()) return emptyList()
        val notified = dao.findByStops(stops.map { it.id })
            .map { Triple(it.stopId, it.contentId, it.visitAt) }
            .toSet()
        return stops.filter { Triple(it.id, it.place.contentId, it.visitAt) !in notified }
    }

    override suspend fun markNotified(stops: List<RouteStop>) {
        val now = LocalDateTime.now()
        dao.insertAll(stops.map { NotifiedRainEntity(it.id, it.place.contentId, it.visitAt, now) })
    }

    override suspend fun deletePast(now: LocalDateTime) = dao.deleteBefore(now)
}