package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.ThemeMode
import kotlinx.coroutines.flow.Flow

//앱 설정. 값이 바뀌면 Flow로 다시 흘러나와 화면이 바로 따라 바뀐다
interface SettingsRepository {
    val themeMode: Flow<ThemeMode>

    suspend fun setThemeMode(mode: ThemeMode)
}