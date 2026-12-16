package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.TravelMode
import com.shp.tripvision.schedule.computeSchedule
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalTime

//실제 assets/sample_legs.json(App/tools/make_sample_legs.py가 만든 파일)으로 예시 경로를 만든다.
//SampleRoutes.kt의 장소·출발지·도착지를 바꾸고 스크립트를 다시 돌리지 않으면 여기서 "계산 필요"로 잡힌다.
class SampleRoutesTest {
    //PC 단위 테스트는 모듈 폴더(App/app)에서 실행된다
    private val json = File("src/main/assets/sample_legs.json").readText()
    private val routes = SampleRoutes.withLegs(json)

    @Test
    fun 모든_날의_구간이_파일에_있고_시각이_계산된다() {
        routes.flatMap { it.days }.forEach { day ->
            assertFalse("${day.date} 구간이 파일에 없다", day.needsCalc)
            assertEquals(day.stops.size + 1, day.legs.size)
        }
    }

    @Test
    fun 부산_1박_2일_도착_시각() {
        val (day1, day2) = routes.first { it.title == "부산 1박 2일" }.days
        //09:00 부산역 → 60분 해운대(90분) → 87분 감천(120분) → 17분 자갈치(90분) → 13분 개미집(60분) → 19분 토요코인
        assertEquals(
            listOf("10:00", "12:57", "15:14", "16:57"),
            day1.stops.map { it.visitAt.toLocalTime().toString() }
        )
        assertEquals(LocalTime.of(18, 16), computeSchedule(day1)!!.endArrival.toLocalTime())
        assertEquals(TravelMode.WALK, day1.legs[3].mode)          // 자갈치 → 개미집은 걸어서 13분
        //2일차는 마감 16:00 안에 부산역 도착 (15:04)
        assertEquals(LocalTime.of(15, 4), computeSchedule(day2)!!.endArrival.toLocalTime())
        assertEquals(null, computeSchedule(day2)!!.overDeadline)
    }

    @Test
    fun 대중교통_구간에는_실제_노선_좌표가_있다() {
        val legs = routes.flatMap { it.days }.flatMap { it.legs }
        assertTrue(legs.filter { it.mode == TravelMode.TRANSIT }.all { it.path.size > 2 && it.transit != null })
    }
}
