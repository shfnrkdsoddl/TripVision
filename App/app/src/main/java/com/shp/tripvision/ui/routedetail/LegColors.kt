package com.shp.tripvision.ui.routedetail

import androidx.compose.ui.graphics.Color

/*
 * 구간 색 (12-13 결정 5-⑥, C4): 8색을 구간 순서대로 돌려 쓴다. 지도 선과 타임라인 구간 막대가 같은 색.
 * 색약에서도 구별되도록 Okabe–Ito 팔레트를 바탕으로 하고, 지도 바탕에서 잘 안 보이는 노랑·하늘색은 뺐다.
 */
private val LEG_COLORS = listOf(
    Color(0xFF0072B2), // 파랑
    Color(0xFFE69F00), // 주황
    Color(0xFF009E73), // 초록
    Color(0xFFCC79A7), // 분홍
    Color(0xFFD55E00), // 다홍
    Color(0xFF6A3D9A), // 보라
    Color(0xFF8C6D31), // 갈색
    Color(0xFF525252), // 짙은 회색
)

fun legColor(order: Int): Color = LEG_COLORS[order.mod(LEG_COLORS.size)]