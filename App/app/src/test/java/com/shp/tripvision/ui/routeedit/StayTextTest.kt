package com.shp.tripvision.ui.routeedit

import org.junit.Assert.assertEquals
import org.junit.Test

class StayTextTest {
    @Test
    fun 한_시간_미만은_분만() {
        assertEquals("40분", stayText(40))
        assertEquals("10분", stayText(10))
    }

    @Test
    fun 정각은_시간만() {
        assertEquals("1시간", stayText(60))
        assertEquals("8시간", stayText(480))
    }

    @Test
    fun 나머지가_있으면_시간과_분() {
        assertEquals("1시간 30분", stayText(90))
        assertEquals("2시간 10분", stayText(130))
    }
}
