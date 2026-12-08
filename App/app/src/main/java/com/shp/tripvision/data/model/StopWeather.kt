package com.shp.tripvision.data.model

//경로 장소 하나의 방문 시각 날씨. 서버가 기상청 단기예보로 판단.
data class StopWeather(
    val stopId: Long,
    val forecastAvailable: Boolean, //단기예보는 약 3일 뒤 까지만 있음.
    val isRain: Boolean,            //강수형태가 비,눈이거나 강수확률이 70%이상
    val precipitation: String?,     //강수형태: 없음 / 비 / 비,눈 / 눈 / 소나기
    val probability: Int?,          //강수확률
    val temperature: Double?,       //기온
    val alerts: Set<WeatherAlert>,  //비 눈 폭염 한파 경고
    val isOutdoor: Boolean,         //실내일 경우 비,눈이 와도 경고 하지 않음.
) {
    //경고를 띄울 장소인가: 경고가 하나라도 있고 야외, 혼합 장소. 실내는 날씨와 상관없이 갈 수 있다.
    val isWarning: Boolean get() = alerts.isNotEmpty() && isOutdoor
}
