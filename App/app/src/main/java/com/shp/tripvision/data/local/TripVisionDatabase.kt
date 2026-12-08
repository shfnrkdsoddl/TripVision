package com.shp.tripvision.data.local

import androidx.room.AutoMigration
import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.TypeConverters


//앱 DB. 테이블을 바꾸면 version을 올리고 마이그레이션을 쓴다.
//exportSchema = true: 스키마 JSON이 app/schemas/에 생기고 git에 남는다.
//version 2 (12-08): 비 예보 알림 기록(notified_rain) 추가. 새 테이블만 생겨 자동 마이그레이션으로 충분하다.

@Database(
    entities = [RouteEntity::class, RouteStopEntity::class, NotifiedRainEntity::class],
    version = 2,
    exportSchema = true,
    autoMigrations = [AutoMigration(from = 1, to = 2)]
)
@TypeConverters(Converters::class)
abstract class TripVisionDatabase : RoomDatabase() {
    abstract fun routeDao(): RouteDao
    abstract fun notifiedRainDao(): NotifiedRainDao
}