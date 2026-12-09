package com.shp.tripvision.data.model

//화면 모드. SYSTEM은 휴대폰 설정(다크 모드 여부)을 따라간다
enum class ThemeMode(val label: String) {
    SYSTEM("시스템"),
    LIGHT("라이트"),
    DARK("다크")
}