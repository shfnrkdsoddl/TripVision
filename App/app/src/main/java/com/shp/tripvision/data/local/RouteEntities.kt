package com.shp.tripvision.data.local

import androidx.room.ColumnInfo
import androidx.room.Embedded
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey
import androidx.room.Relation
import com.shp.tripvision.data.model.PlaceType
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

//경로 한 줄. id가 0이면 Room이 번호를 매긴다.
@Entity(tableName = "routes")
data class RouteEntity(
    @PrimaryKey(autoGenerate = true) val id: Long,
    val title: String,
    val startDate: LocalDate
)

//경로 안의 장소 한 줄. 장소 정보는 같은줄에 저장(서버 OFF라도 경로 확인 가능)
//경로 삭제시 장소 줄도 함께 삭제(CASCADE)
@Entity(
    tableName = "route_stops",
    foreignKeys = [
        ForeignKey(
            entity = RouteEntity::class,
            parentColumns = ["id"],
            childColumns = ["routeId"],
            onDelete = ForeignKey.CASCADE
        )
    ],
    indices = [Index("routeId")],
)
data class RouteStopEntity(
    @PrimaryKey(autoGenerate = true) val id: Long,
    val routeId: Long,
    val stopOrder: Int,
    val visitAt: LocalDateTime,          // 12-14부터: 계산된 도착 시각 (출발 시각 + 이동 + 앞 장소 머무는 시간)
    //머무는 시간(분). 마이그레이션의 DEFAULT 60과 Room이 기대하는 기본값을 맞추려고 defaultValue를 적는다.
    @ColumnInfo(defaultValue = "60") val stayMinutes: Int = 60,
    @Embedded(prefix = "place_") val place: PlaceColumns,
)

//route_stops에 함께 저장하는 장소 정보.
data class PlaceColumns(
    val contentId: String,
    val title: String,
    val contentType: PlaceType,
    val lat: Double,
    val lon: Double,
    val addr: String?,
    val image: String?
)

data class RouteWithStops(
    @Embedded val route: RouteEntity,
    @Relation(parentColumn = "id", entityColumn = "routeId")
    val stops: List<RouteStopEntity>
)

//이동 수단. Room은 enum을 이름(TEXT)으로 저장한다.
enum class TravelMode { WALK, TRANSIT }

//하루의 출발지·도착지 한 곳 (숙소·교통 거점, 서버 /origins의 항목). 장소처럼 이름·좌표를 함께 저장한다.
data class EndpointColumns(
    val id: String,          // hub:… 또는 lodging:…  (서버 /route/legs의 from_id/to_id로 그대로 보낸다)
    val name: String,
    val kind: String,        // hub / lodging
    val lat: Double,
    val lon: Double
)

//경로의 하루. 출발지 → 장소들 → 도착지 (12-13 결정 5-①, S2)
//출발지·도착지·출발 시각이 비어 있거나 계산이 실패하면 needsCalc = true ("시각 계산 필요")
@Entity(
    tableName = "route_days",
    primaryKeys = ["routeId", "date"],
    foreignKeys = [
        ForeignKey(entity = RouteEntity::class, parentColumns = ["id"], childColumns = ["routeId"],
            onDelete = ForeignKey.CASCADE)
    ],
)
data class RouteDayEntity(
    val routeId: Long,
    val date: LocalDate,
    @Embedded(prefix = "start_") val start: EndpointColumns?,
    val departAt: LocalTime?,
    @Embedded(prefix = "end_") val end: EndpointColumns?,
    val deadline: LocalTime?,       // 도착지 마감 (예: KTX 18:30). 없으면 null
    val needsCalc: Boolean
)

//하루 안의 구간 하나 (legOrder 0 = 출발지 → 첫 장소). 서버 /route/legs의 결과를 저장한다(결정 6, R3).
//편집·비교하는 값은 열로, 보여 주기만 하는 덩어리(경로 좌표, 대중교통 단계)는 JSON 열로 둔다(T-B).
@Entity(
    tableName = "route_legs",
    primaryKeys = ["routeId", "date", "legOrder"],
    foreignKeys = [
        ForeignKey(entity = RouteEntity::class, parentColumns = ["id"], childColumns = ["routeId"],
            onDelete = ForeignKey.CASCADE)
    ],
)
data class RouteLegEntity(
    val routeId: Long,
    val date: LocalDate,
    val legOrder: Int,
    val fromKey: String,                 // 장소 contentId 또는 출발지 id. 바뀐 구간만 다시 받을 때 비교한다
    val toKey: String,
    val mode: TravelMode,                // 실제로 쓴 수단
    val requestedMode: TravelMode?,      // 사용자가 고른 수단 (null = 자동)
    val minutes: Double,
    val meters: Int,
    val walkMinutes: Double,             // 도보로 갈 때 (수단 바꾸기 시트에서 비교)
    val walkMeters: Int,
    val transitStatus: String,           // used / not_needed / slower / no_route / unavailable
    val fetchedAt: LocalDateTime,        // 이 구간을 서버에서 받은 시각 (30일 지나면 "오래된 정보", U4)
    val transitStale: Boolean,           // 서버가 30일 지난 대중교통 캐시를 썼다
    val path: List<LegPoint>,            // JSON
    val transit: TransitJson?            // JSON
)