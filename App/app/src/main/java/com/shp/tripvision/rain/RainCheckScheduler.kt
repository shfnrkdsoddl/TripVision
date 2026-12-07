package com.shp.tripvision.rain

import android.content.Context
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import java.util.concurrent.TimeUnit

//비 예보 확인 예약. 기상청 단기예보가 3시간마다 갱신되므로 3시간 간격으로 확인한다 (12-07 결정)
object RainCheckScheduler {
    private const val PERIODIC_WORK = "rain-check"
    private const val ONE_TIME_WORK = "rain-check-now"
    private const val INTERVAL_HOURS = 3L

    //서버를 불러야 하므로 네트워크가 있을 때만 돈다
    private val constraints = Constraints.Builder()
        .setRequiredNetworkType(NetworkType.CONNECTED)
        .build()

    //앱이 시작될 때마다 불린다. KEEP: 이미 예약돼 있으면 그대로 둔다(매번 새로 예약하면 주기가 처음부터 다시 시작된다)
    fun schedulePeriodic(context: Context) {
        val request = PeriodicWorkRequestBuilder<RainCheckWorker>(INTERVAL_HOURS, TimeUnit.HOURS)
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(context)
            .enqueueUniquePeriodicWork(PERIODIC_WORK, ExistingPeriodicWorkPolicy.KEEP, request)
    }

    fun checkNow(context: Context) {
        val request = OneTimeWorkRequestBuilder<RainCheckWorker>()
            .setConstraints(constraints)
            .build()
        WorkManager.getInstance(context)
            .enqueueUniqueWork(ONE_TIME_WORK, ExistingWorkPolicy.REPLACE, request)
    }

}