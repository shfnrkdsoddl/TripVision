package com.shp.tripvision.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val LightColorScheme = lightColorScheme(
    primary = Teal40,
    onPrimary = Color.White,
    primaryContainer = Teal90,
    onPrimaryContainer = Teal10,
    secondary = Navy40,
    onSecondary = Color.White,
    secondaryContainer = Navy90,
    onSecondaryContainer = Navy10,
    tertiary = Coral40,
    onTertiary = Color.White,
    tertiaryContainer = Coral90,
    onTertiaryContainer = Coral10,
    background = Sea99,
    onBackground = Ink10,
    surface = Sea99,
    onSurface = Ink10,
    surfaceVariant = Sea90,
    onSurfaceVariant = Ink30,
    surfaceContainerLowest = Color.White,
    surfaceContainerLow = Color.White,      // 카드: 바탕(Sea99) 위에 흰 카드
    surfaceContainer = Sea95,
    surfaceContainerHigh = Sea93,
    surfaceContainerHighest = Sea90,
    outline = Ink50,
    outlineVariant = Sea90,
    inverseSurface = Navy40,                // 날씨 경고 배너 바탕
    inverseOnSurface = Navy90,
)

private val DarkColorScheme = darkColorScheme(
    primary = Teal80,
    onPrimary = Teal20,
    primaryContainer = Teal30,
    onPrimaryContainer = Teal90,
    secondary = Navy80,
    onSecondary = Navy20,
    secondaryContainer = Navy40,
    onSecondaryContainer = Navy90,
    tertiary = Coral80,
    onTertiary = Coral20,
    tertiaryContainer = Coral30,
    onTertiaryContainer = Coral90,
    background = Deep6,
    onBackground = Mist90,
    surface = Deep6,
    onSurface = Mist90,
    surfaceVariant = Ink30,
    onSurfaceVariant = Mist80,
    surfaceContainerLowest = Deep6,
    surfaceContainerLow = Deep10,
    surfaceContainer = Deep12,
    surfaceContainerHigh = Deep17,
    surfaceContainerHighest = Deep22,
    outline = Mist60,
    outlineVariant = Ink30,
    inverseSurface = Navy90,                // 날씨 경고 배너 바탕 (다크에서는 밝은 남색)
    inverseOnSurface = Navy40,
)

// 동적 색상(배경화면 색을 따라감)은 쓰지 않는다. 앱 고유의 색으로 "부산 바다" 인상을 준다 (12-09)
@Composable
fun MyApplicationTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = if (darkTheme) DarkColorScheme else LightColorScheme,
        typography = Typography,
        content = content
    )
}