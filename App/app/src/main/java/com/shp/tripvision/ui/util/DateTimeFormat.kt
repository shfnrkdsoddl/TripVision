package com.shp.tripvision.ui.util

import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale

private val monthDayFormat = DateTimeFormatter.ofPattern("M월 d일(E)", Locale.KOREAN)  // 12월 6일(토)
private val dayFormat = DateTimeFormatter.ofPattern("d일(E)", Locale.KOREAN)            // 7일(일)
private val shortDateFormat = DateTimeFormatter.ofPattern("M/d")                       // 12/6
private val timeFormat = DateTimeFormatter.ofPattern("HH:mm")                          // 13:00

fun LocalDate.toMonthDay(): String = format(monthDayFormat)
fun LocalDate.toDay(): String = format(dayFormat)
fun LocalDate.toShortDate(): String = format(shortDateFormat)
fun LocalDateTime.toTime(): String = format(timeFormat)

//DatePicker는 날짜를 UTC 자정의 밀리초로 다룬다.
fun LocalDate.toUtcMillis(): Long = atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli()

fun LocalTime.toTime(): String = format(timeFormat)