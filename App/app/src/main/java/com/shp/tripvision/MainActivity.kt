package com.shp.tripvision

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.ThemeMode
import com.shp.tripvision.data.repository.SettingsRepository
import com.shp.tripvision.navigation.TripVisionApp
import com.shp.tripvision.ui.theme.MyApplicationTheme
import dagger.hilt.android.AndroidEntryPoint
import javax.inject.Inject

@AndroidEntryPoint
class MainActivity : ComponentActivity() {

    //Activity는 생성자를 직접 만들 수 없어 필드로 주입받는다
    @Inject
    lateinit var settingsRepository: SettingsRepository

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            //저장된 값을 읽기 전 첫 화면은 SYSTEM으로 그린다
            val themeMode by settingsRepository.themeMode
                .collectAsStateWithLifecycle(initialValue = ThemeMode.SYSTEM)
            val darkTheme = when (themeMode) {
                ThemeMode.SYSTEM -> isSystemInDarkTheme()
                ThemeMode.LIGHT -> false
                ThemeMode.DARK -> true
            }

            //상태 표시줄 아이콘 색도 앱 모드를 따라가게 한다.
            //기본 enableEdgeToEdge()는 휴대폰 설정만 보므로, 앱만 라이트일 때 흰 아이콘이 흰 바탕에 묻힌다
            DisposableEffect(darkTheme) {
                val style = if (darkTheme) {
                    SystemBarStyle.dark(Color.TRANSPARENT)
                } else {
                    SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT)
                }
                enableEdgeToEdge(statusBarStyle = style, navigationBarStyle = style)
                onDispose {}
            }

            MyApplicationTheme(darkTheme = darkTheme) {
                TripVisionApp()
            }
        }
    }
}