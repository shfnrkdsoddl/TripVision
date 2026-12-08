package com.shp.tripvision.data.remote

import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.data.model.WeatherAlert
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

//서버에는 장소 id와 방문 시각만 전송. 이름, 좌표는 서버가 자기 데이터에서 찾는다
@Serializable
data class StopDto(
    @SerialName("stop_id") val stopId: Long,
    @SerialName("content_id") val contentId: String,
    @SerialName("visit_at") val visitAt: String,
)

@Serializable
data class StopRainDto(
    @SerialName("stop_id") val stopId: Long,
    val indoor: String?,
    @SerialName("forecast_available") val forecastAvailable: Boolean,
    val rain: Boolean,
    val pty: String?,
    val pop: Int?,
    val tmp: Double? = null,                //기온(°C)
    val alerts: List<String> = emptyList()  //rain / snow / heat / cold
)

fun RouteStop.toDto(): StopDto =
    StopDto(stopId = id, contentId = place.contentId, visitAt = visitAt.toString())

@Serializable
data class WeatherRequestDto(val stops: List<StopDto>)

@Serializable
data class WeatherResponseDto(val stops: List<StopRainDto>)

fun StopRainDto.toModel(): StopWeather = StopWeather(
    stopId = stopId,
    forecastAvailable = forecastAvailable,
    isRain = rain,
    precipitation = pty,
    probability = pop,
    temperature = tmp,
    alerts = alerts.mapNotNull(WeatherAlert::fromCode).toSet(),
    isOutdoor = indoor == "outdoor" || indoor == "mixed"
)
