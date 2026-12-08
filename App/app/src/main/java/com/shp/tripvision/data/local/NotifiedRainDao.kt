package com.shp.tripvision.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import java.time.LocalDateTime

@Dao
interface NotifiedRainDao {
    @Query("SELECT * FROM notified_rain WHERE stopId IN (:stopIds)")
    suspend fun findByStops(stopIds: List<Long>) : List<NotifiedRainEntity>

    //이미 있는 기록이면 그대로 둔다
    @Insert(onConflict = OnConflictStrategy.IGNORE)
    suspend fun insertAll(rows: List<NotifiedRainEntity>)

    //방문 시각이 지난 기록은 더 쓸 일이 없다. 날짜는 고정 길이 ISO 문자열이라 글자 비교가 곧 시간 비교다(Converters)
    @Query("DELETE FROM notified_rain WHERE visitAt < :now")
    suspend fun deleteBefore(now: LocalDateTime)

}