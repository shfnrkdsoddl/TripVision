package com.shp.tripvision.ui.routedetail

import org.junit.Assert.assertEquals
import org.junit.Test

class LegColorsTest {
    @Test
    fun 여덟_색을_구간_순서대로_돌려_쓴다() {
        val first8 = (0 until 8).map { legColor(it) }
        assertEquals(8, first8.toSet().size)        // 한 바퀴 안에서는 모두 다른 색
        assertEquals(legColor(0), legColor(8))      // 아홉 번째 구간은 첫 색으로
        assertEquals(legColor(3), legColor(11))
    }
}
