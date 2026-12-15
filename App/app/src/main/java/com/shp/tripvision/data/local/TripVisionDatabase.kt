package com.shp.tripvision.data.local

import androidx.room.AutoMigration
import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.TypeConverters


//앱 DB. 테이블을 바꾸면 version을 올리고 마이그레이션을 쓴다.
//exportSchema = true: 스키마 JSON이 app/schemas/에 생기고 git에 남는다.
//version 2 (12-08): 비 예보 알림 기록(notified_rain) 추가. 새 테이블만 생겨 자동 마이그레이션으로 충분하다.
//version 3 (12-14): 하루 출발, 도착(route_days), 구간(route_legs), 머무는 시간(route_stops.stayMinutes). 데이터 옮기기가 필요해 수동 마이그레이션.
//version 4 (12-14): route_stops.dayDate(장소가 속한 날). NOT NULL이라 테이블을 다시 만들어 옮긴다.
//version 5 (12-15): 출발지·도착지의 종류(category)와 주소(addr). null 허용 열만 늘어 자동 마이그레이션.
@Database(
    entities = [RouteEntity::class, RouteStopEntity::class, NotifiedRainEntity::class,
        RouteDayEntity::class, RouteLegEntity::class],
    version = 5,
    exportSchema = true,
    autoMigrations = [AutoMigration(from = 1, to = 2), AutoMigration(from = 4, to = 5)]
)
@TypeConverters(Converters::class)
abstract class TripVisionDatabase : RoomDatabase() {
    abstract fun routeDao(): RouteDao
    abstract fun notifiedRainDao(): NotifiedRainDao
}