package com.shp.tripvision.data.local

import androidx.room.TypeConverter
import com.shp.tripvision.data.model.GeoPoint
import com.shp.tripvision.data.model.Transit
import kotlinx.serialization.json.Json
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.format.DateTimeFormatter

//Room은 LocalDate/LocalDateTime을 모르므로 문자열로 변환해 저장한다.
//길이가 고정된 ISO 형식이라 글자 순 정렬이 곧 시간 순 정렬이고, DB를 열어 봐도 읽을 수 있다.
class Converters {
    @TypeConverter
    fun fromLocalDate(value: LocalDate?): String? = value?.format(DATE)

    @TypeConverter
    fun toLocalDate(value: String?): LocalDate? = value?.let { LocalDate.parse(it, DATE) }

    @TypeConverter
    fun fromLocalDateTime(value: LocalDateTime?): String? = value?.format(DATE_TIME)

    @TypeConverter
    fun toLocalDateTime(value: String?): LocalDateTime? = value?.let { LocalDateTime.parse(it, DATE_TIME) }

    @TypeConverter
    fun fromLocalTime(value: LocalTime?): String? = value?.format(TIME)

    @TypeConverter
    fun toLocalTime(value: String?): LocalTime? = value?.let { LocalTime.parse(it, TIME) }

    @TypeConverter
    fun fromPath(value: List<GeoPoint>): String = JSON.encodeToString(value)

    @TypeConverter
    fun toPath(value: String): List<GeoPoint> = JSON.decodeFromString(value)

    @TypeConverter
    fun fromTransit(value: Transit?): String? = value?.let { JSON.encodeToString(it) }

    @TypeConverter
    fun toTransit(value: String?): Transit? = value?.let { JSON.decodeFromString(it) }


    private companion object {
        val DATE: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd")
        val DATE_TIME: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss")  // 초까지 고정 길이

        val TIME: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
        //모르는 필드가 와도 깨지지 않게 (나중에 JSON 모양을 늘려도 예전 행을 읽을 수 있다)
        val JSON = Json { ignoreUnknownKeys = true }
    }
}