package com.shp.tripvision.data.local

import androidx.room.testing.MigrationTestHelper
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

//버전 2 DB를 만들고 데이터를 넣은 뒤 3으로 옮겨, 스키마(3.json과 일치)와 데이터를 확인한다.
@RunWith(AndroidJUnit4::class)
class MigrationTest {
    @get:Rule
    val helper = MigrationTestHelper(
        InstrumentationRegistry.getInstrumentation(),
        TripVisionDatabase::class.java
    )

    @Test
    fun migrate2To3_기존_시각은_유지하고_날짜마다_계산_필요한_하루를_만든다() {
        helper.createDatabase(DB, 2).apply {
            execSQL("INSERT INTO routes (id, title, startDate) VALUES (1, '부산 1박 2일', '2026-12-20')")
            execSQL(stop(10, 1, 0, "2026-12-20T10:00:00"))
            execSQL(stop(11, 1, 1, "2026-12-20T14:00:00"))
            execSQL(stop(12, 1, 0, "2026-12-21T11:00:00"))
            execSQL("INSERT INTO routes (id, title, startDate) VALUES (2, '빈 경로', '2026-12-25')")
            close()
        }

        // 마이그레이션 실행 + 결과 스키마가 3.json과 같은지 검사(validateDroppedTables = true)
        val db = helper.runMigrationsAndValidate(DB, 3, true, MIGRATION_2_3)

        db.query("SELECT visitAt, stayMinutes FROM route_stops WHERE id = 11").use {
            it.moveToFirst()
            assertEquals("2026-12-20T14:00:00", it.getString(0))   // 방문 시각 그대로
            assertEquals(60, it.getInt(1))                          // 머무는 시간 기본 60분
        }
        val days = mutableListOf<String>()
        db.query("SELECT routeId, date, needsCalc, start_id FROM route_days ORDER BY routeId, date").use {
            while (it.moveToNext()) {
                days += "${it.getLong(0)}/${it.getString(1)}/${it.getInt(2)}/${it.getString(3)}"
            }
        }
        assertEquals(listOf("1/2026-12-20/1/null", "1/2026-12-21/1/null", "2/2026-12-25/1/null"), days)
        db.query("SELECT COUNT(*) FROM route_legs").use { it.moveToFirst(); assertEquals(0, it.getInt(0)) }
    }

    private fun stop(id: Long, routeId: Long, order: Int, visitAt: String) =
        "INSERT INTO route_stops (id, routeId, stopOrder, visitAt, place_contentId, place_title, " +
                "place_contentType, place_lat, place_lon, place_addr, place_image) " +
                "VALUES ($id, $routeId, $order, '$visitAt', 'c$id', '장소$id', 'ATTRACTION', 35.1, 129.0, NULL, NULL)"

    private companion object {
        const val DB = "migration-test.db"
    }
}