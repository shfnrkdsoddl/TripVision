package com.shp.tripvision.data.local

import androidx.room.Room
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test
import org.junit.runner.RunWith
import javax.inject.Provider

//처음 DB를 만들 때 예시 경로 2개가 assets/sample_legs.json의 구간과 함께 들어가는지 (12-16 8단계).
//휴대폰 앱 데이터를 건드리지 않게 메모리 DB에 같은 콜백을 붙여 확인한다.
@RunWith(AndroidJUnit4::class)
class SampleRoutesCallbackTest {
    private val context = InstrumentationRegistry.getInstrumentation().targetContext
    private lateinit var db: TripVisionDatabase

    @After
    fun close() = db.close()

    @Test
    fun 예시_경로가_구간과_계산된_시각을_가지고_들어간다() = runBlocking {
        db = Room.inMemoryDatabaseBuilder(context, TripVisionDatabase::class.java)
            .addCallback(SampleRoutesCallback(context, Provider { db.routeDao() }))
            .build()
        val dao = db.routeDao()
        //콜백은 DB가 처음 열릴 때(onCreate) 백그라운드에서 넣는다. 두 경로가 들어올 때까지 기다린다
        val routes = withTimeout(10_000) {
            dao.observeRoutes().first { it.size == 2 }
        }.map { it.toModel() }

        val busan = routes.first { it.title == "부산 1박 2일" }
        assertEquals(2, busan.days.size)
        busan.days.forEach { day ->
            assertFalse(day.needsCalc)
            assertEquals(day.stops.size + 1, day.legs.size)
        }
        assertEquals("토요코인 부산역Ⅰ", busan.days[0].end?.name)
        assertEquals("12:57", busan.days[0].stops[1].visitAt.toLocalTime().toString())   // 감천문화마을
        assertEquals(3, routes.first { it.title == "해운대 당일치기" }.days.single().legs.size)
    }
}
