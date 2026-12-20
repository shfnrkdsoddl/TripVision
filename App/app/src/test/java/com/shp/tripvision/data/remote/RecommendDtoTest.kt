package com.shp.tripvision.data.remote

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RecommendDtoTest {
    private val json = Json { ignoreUnknownKeys = true }   // NetworkModule과 같은 설정

    private fun response(extra: String) = json.decodeFromString<RecommendResponseDto>(
        """{"recommendation_id":"r","alternatives":[{"content_id":"1","title":"박물관","content_type_id":14,
        "lat":35.1,"lon":129.0,"addr":null,"image":null,"indoor":"indoor","km":1.0,"detour_km":1.6,$extra
        "reason":"비슷하다"}],"meta":{"candidates":10,"attempts":1}}"""
    ).toModel().alternatives.single()

    @Test
    fun 늘어나는_이동_시간을_받고_없거나_null이면_null() {
        assertEquals(12, response("\"added_minutes\":12,").addedMinutes)
        assertNull(response("\"added_minutes\":null,").addedMinutes)
        assertNull(response("").addedMinutes)   // 배포 전 서버
    }

    @Test
    fun 출발지와_도착지를_함께_보낸다() {
        val body = json.encodeToString(RecommendRequestDto(emptyList(), 1, "hub:busan_station", null))
        assertTrue(body, "\"start_id\":\"hub:busan_station\"" in body && "\"end_id\":null" in body)
    }
}
