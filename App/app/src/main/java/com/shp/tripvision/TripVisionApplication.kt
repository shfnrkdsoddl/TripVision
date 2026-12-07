package com.shp.tripvision

import android.app.Application
import androidx.hilt.work.HiltWorkerFactory
import androidx.work.Configuration
import com.shp.tripvision.rain.RainCheckScheduler
import com.shp.tripvision.rain.RainNotifier
import dagger.hilt.android.HiltAndroidApp
import javax.inject.Inject

@HiltAndroidApp
class TripVisionApplication : Application(), Configuration.Provider {
    //Worker도 Hilt로 의존성(Repository)을 받게 한다. 매니페스트에서 WorkManager 기본 초기화를 껐기 때문에 여기서 설정한다.
    @Inject
    lateinit var workerFactory: HiltWorkerFactory

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder().setWorkerFactory(workerFactory = workerFactory).build()

    override fun onCreate() {
        super.onCreate()
        RainNotifier.createChannel(this)
        RainCheckScheduler.schedulePeriodic(this)
    }
}