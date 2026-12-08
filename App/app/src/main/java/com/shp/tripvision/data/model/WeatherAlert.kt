package com.shp.tripvision.data.model

//날씨 경고 종류. code는 서버가 보내는 값(/weather/rain의 alerts)과 같다. 기준은 서버가 정한다(비 70%, 폭염 32°C, 한파 -5°C)
enum class WeatherAlert(val code: String) {
    RAIN("rain"),
    SNOW("snow"),
    HEAT("heat"),
    COLD("cold");

    companion object {
        //모르는 값(서버에 새 경고가 생긴 경우)은 무시한다

        fun fromCode(code: String): WeatherAlert? = entries.firstOrNull { it.code == code }
    }
}