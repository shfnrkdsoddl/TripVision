package com.shp.tripvision.data.model

//경로 장소 하나의 방문 시각 비 예보. 서버가 기상청 단기예보로 판단.
data class StopWeather(
    val stopId: Long,
    val forecastAvailable: Boolean, //단기예보는 약 3일 뒤 까지만 있음.
    val isRain: Boolean,            //강수형태가 비,눈이거나 강수확률이 70%이상
    val precipitation: String?,     //강수형태: 없음 / 비 / 비,눈 / 눈 / 소나기
    val probability: Int?,          //강수확률
    val isOutdoor: Boolean,         //실내일 경우 비,눈이 와도 경고 하지 않음.
)
