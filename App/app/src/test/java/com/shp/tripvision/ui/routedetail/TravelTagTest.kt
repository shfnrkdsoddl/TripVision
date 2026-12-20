package com.shp.tripvision.ui.routedetail

import com.shp.tripvision.data.model.Alternative
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import org.junit.Assert.assertEquals
import org.junit.Test

class TravelTagTest {
    private fun alt(addedMinutes: Int?, detourKm: Double = 1.6) = Alternative(
        place = Place("1", "박물관", PlaceType.CULTURE, 35.1, 129.0, null, null),
        isIndoor = true, distanceKm = 1.0, detourKm = detourKm, addedMinutes = addedMinutes, reason = "",
    )

    @Test
    fun 실제_이동_시간을_알면_분으로() {
        assertEquals("이동 +12분", travelTag(alt(12)))
        assertEquals("이동 -5분", travelTag(alt(-5)))
        assertEquals("이동 시간 같음", travelTag(alt(0)))
    }

    @Test
    fun 모르면_직선거리로() {
        assertEquals("동선 +1.6km", travelTag(alt(null)))
        assertEquals("동선 -0.4km", travelTag(alt(null, detourKm = -0.4)))
    }
}
