package com.shp.tripvision.data.local

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.TypeConverters


//앱 DB. 테이블을 바꾸면 version을 올리고 마이그레이션을 쓴다.
//exportSchema = true: 스키마 JSON이 app/schemas/에 생기고 git에 남는다.

@Database(entities = [RouteEntity::class, RouteStopEntity::class], version = 1, exportSchema = true)
@TypeConverters(Converters::class)
abstract class TripVisionDatabase : RoomDatabase() {
    abstract fun routeDao(): RouteDao
}