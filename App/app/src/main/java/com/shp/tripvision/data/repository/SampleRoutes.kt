package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.EndpointKind
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.remote.LegOutDto
import com.shp.tripvision.data.remote.toModel
import com.shp.tripvision.schedule.planLegs
import com.shp.tripvision.schedule.withLegs
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime


//예시 경로. 처음 DB 생성시 한 번 넣고, Fake 저장소도 쓴다.
//구간은 미리 계산해 assets/sample_legs.json에 두고(App/tools/make_sample_legs.py), 처음 DB를 만들 때 withLegs로 붙인다 (12-16 8단계)
object SampleRoutes {
    val all: List<Route> get() = listOf(busanTrip, haeundaeTrip)

    /** 날마다 필요한 구간을 json("출발>도착" 키)에서 찾아 붙이고 시각을 계산한다. 하나라도 없으면 그날은 "계산 필요"로 둔다 */
    fun withLegs(json: String): List<Route> {
        val file = sampleJson.decodeFromString<SampleLegsFile>(json)
        val receivedAt = LocalDateTime.parse(file.generatedAt)
        return all.map { route ->
            route.copy(days = route.days.map days@{ day ->
                val plan = day.planLegs() ?: return@days day
                val fetched = plan.requests.map { req ->
                    file.legs["${req.fromKey}>${req.toKey}"]?.toModel(req.order, receivedAt) ?: return@days day
                }
                day.withLegs(plan, fetched)
            })
        }
    }
}

private val sampleJson = Json { ignoreUnknownKeys = true }

//assets/sample_legs.json 모양 (make_sample_legs.py가 만든다). legs의 값은 서버 /route/legs 응답의 구간 그대로
@Serializable
private data class SampleLegsFile(
    @SerialName("generated_at") val generatedAt: String,
    val legs: Map<String, LegOutDto>,
)

private object FakeEndpoints {
    val busanStation = Endpoint(
        "hub:busan_station", "부산역", EndpointKind.HUB, 35.115726, 129.039903,
        category = "기차역 (KTX·지하철 1호선)",
    )
    val toyokoInn = Endpoint(
        "lodging:3270000-201-2008-00002", "토요코인 부산역Ⅰ", EndpointKind.LODGING, 35.1141198, 129.040788,
        category = "관광호텔", addr = "부산광역시 동구 중앙대로196번길 12 (초량동)",
    )
}

private object FakePlaces {
    val haeundaeBeach = Place(
        contentId = "126081",
        title = "해운대해수욕장",
        contentType = PlaceType.ATTRACTION,
        lat = 35.1590840227,
        lon = 129.1602785648,
        addr = "부산광역시 해운대구 해운대해변로 264",
        image = null,
    )
    val gamcheonVillage = Place(
        contentId = "1997221",
        title = "부산 감천문화마을",
        contentType = PlaceType.ATTRACTION,
        lat = 35.0974606978,
        lon = 129.0105969965,
        addr = "부산광역시 사하구 감내2로 203",
        image = null,
    )
    val jagalchiMarket = Place(
        contentId = "132190",
        title = "부산 자갈치시장",
        contentType = PlaceType.SHOPPING,
        lat = 35.0966111701,
        lon = 129.0305757138,
        addr = "부산광역시 중구 자갈치해안로 52",
        image = null,
    )
    val gaemijip = Place(
        contentId = "2609623",
        title = "개미집 본점",
        contentType = PlaceType.RESTAURANT,
        lat = 35.1007609882,
        lon = 129.0301203552,
        addr = "부산광역시 중구 중구로30번길 21-1",
        image = null,
    )
    val huinnyeoulVillage = Place(
        contentId = "2684712",
        title = "흰여울문화마을",
        contentType = PlaceType.ATTRACTION,
        lat = 35.0798897489,
        lon = 129.0435396078,
        addr = "부산광역시 영도구 절영로 194",
        image = null,
    )
    val maritimeMuseum = Place(
        contentId = "1825843",
        title = "국립해양박물관",
        contentType = PlaceType.CULTURE,
        lat = 35.0785003395,
        lon = 129.0802910274,
        addr = "부산광역시 영도구 해양로301번길 45",
        image = null,
    )
    val gwangalliBeach = Place(
        contentId = "126078",
        title = "광안리해수욕장",
        contentType = PlaceType.ATTRACTION,
        lat = 35.1531932737,
        lon = 129.1189760936,
        addr = "부산광역시 수영구 광안해변로 219",
        image = null,
    )
}

/** 부산 1박 2일: 와이어프레임의 비 예보 시나리오 대상(감천문화마을, 계산하면 12:57 도착)이 들어 있다. */
private val busanTrip = Route(
    id = 1,
    title = "부산 1박 2일",
    days = listOf(
        RouteDay(
            date = LocalDate.of(2026, 12, 6),
            start = FakeEndpoints.busanStation,
            departAt = LocalTime.of(9, 0),
            stops = listOf(
                RouteStop(id = 1, order = 0, visitAt = LocalDateTime.of(2026, 12, 6, 10, 0), place = FakePlaces.haeundaeBeach, stayMinutes = 90),
                RouteStop(id = 2, order = 1, visitAt = LocalDateTime.of(2026, 12, 6, 13, 0), place = FakePlaces.gamcheonVillage, stayMinutes = 120),
                RouteStop(id = 3, order = 2, visitAt = LocalDateTime.of(2026, 12, 6, 16, 0), place = FakePlaces.jagalchiMarket, stayMinutes = 90),
                RouteStop(id = 4, order = 3, visitAt = LocalDateTime.of(2026, 12, 6, 18, 30), place = FakePlaces.gaemijip, stayMinutes = 60),
            ),
            end = FakeEndpoints.toyokoInn,
        ),
        RouteDay(
            date = LocalDate.of(2026, 12, 7),
            start = FakeEndpoints.toyokoInn,
            departAt = LocalTime.of(10, 0),
            stops = listOf(
                RouteStop(id = 5, order = 0, visitAt = LocalDateTime.of(2026, 12, 7, 10, 0), place = FakePlaces.huinnyeoulVillage, stayMinutes = 90),
                RouteStop(id = 6, order = 1, visitAt = LocalDateTime.of(2026, 12, 7, 13, 0), place = FakePlaces.maritimeMuseum, stayMinutes = 120),
            ),
            end = FakeEndpoints.busanStation,
            deadline = LocalTime.of(16, 0),   // KTX 시각 예
        ),
    ),
)

private val haeundaeTrip = Route(
    id = 2,
    title = "해운대 당일치기",
    days = listOf(
        RouteDay(
            date = LocalDate.of(2026, 12, 20),
            start = FakeEndpoints.busanStation,
            departAt = LocalTime.of(10, 0),
            stops = listOf(
                RouteStop(id = 7, order = 0, visitAt = LocalDateTime.of(2026, 12, 20, 11, 0), place = FakePlaces.gwangalliBeach, stayMinutes = 120),
                RouteStop(id = 8, order = 1, visitAt = LocalDateTime.of(2026, 12, 20, 15, 0), place = FakePlaces.haeundaeBeach, stayMinutes = 150),
            ),
            end = FakeEndpoints.busanStation,
        ),
    ),
)