package com.shp.tripvision.ui.util

import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.data.model.WeatherAlert
import kotlin.math.roundToInt

//경고 종류별 짧은 문구. 예: "비 80%", "소나기 70%", "눈", "폭염 33°C", "한파 -7°C". 상세 화면과 알림이 같이 쓴다
fun StopWeather.alertSummary(): String = alerts.sortedBy { it.ordinal }.joinToString(", ") { alert ->
    when(alert) {
        WeatherAlert.RAIN -> listOfNotNull(
            precipitation?.takeIf { it != "없음" } ?: "비",
            probability?.let { "$it%" }
        ).joinToString(" ")
        WeatherAlert.SNOW -> "눈"
        WeatherAlert.HEAT -> "폭염 ${temperature.toDegrees()}".trim()
        WeatherAlert.COLD -> "한파 ${temperature.toDegrees()}".trim()
    }
}

private fun Double?.toDegrees(): String = this?.let { "${it.roundToInt()}°C" }.orEmpty()