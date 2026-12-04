package com.shp.tripvision.data.local

import androidx.room.Embedded
import androidx.room.Entity
import androidx.room.ForeignKey
import androidx.room.Index
import androidx.room.PrimaryKey
import androidx.room.Relation
import com.shp.tripvision.data.model.PlaceType
import java.time.LocalDate
import java.time.LocalDateTime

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
    val visitAt: LocalDateTime,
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