package com.shp.tripvision.rain

import android.content.Context
import android.util.Log
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.shp.tripvision.data.repository.RainAlertLog
import com.shp.tripvision.data.repository.RouteRepository
import com.shp.tripvision.data.repository.WeatherRepository
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.first
import java.time.LocalDateTime

//저장된 경로 중 앞으로 3일 안의 장소를 서버(/weather/rain)에 물어보고, 야외 장소에 비 예보가 있으면 알린다.
//Context와 WorkerParameters는 WorkManager가 넣고(@Assisted), Repository는 Hilt가 넣는다.
@HiltWorker
class RainCheckWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted params: WorkerParameters,
    private val routeRepository: RouteRepository,
    private val weatherRepository: WeatherRepository,
    private val rainAlertLog: RainAlertLog
) : CoroutineWorker(context, params){

    override suspend fun doWork(): Result {
        val now = LocalDateTime.now()
        val until = now.plusDays(FORECAST_DAYS)
        return try {
            rainAlertLog.deletePast(now)
            for (route in routeRepository.getRoutes().first()) {
                //단기예보는 약 3일 뒤까지만 있어 그 밖의 장소는 묻지 않는다
                val upcoming = route.stops.filter { it.visitAt.isAfter(now) && it.visitAt.isBefore(until) }
                if (upcoming.isEmpty()) continue
                val weather = weatherRepository.checkRain(upcoming)
                val rainy = upcoming.filter { stop ->
                    weather[stop.id]?.let { it.forecastAvailable && it.isRain && it.isOutdoor } == true
                }
                //이미 알린 장소는 빼고, 새로 비 예보가 생긴 장소가 있을 때만 알린다
                val fresh = rainAlertLog.filterNotNotified(rainy)
                val first = fresh.firstOrNull() ?: continue
                val sent = RainNotifier.notify(applicationContext, route, first, weather.getValue(first.id), fresh.size)
                if (sent) rainAlertLog.markNotified(fresh)
            }
            Result.success()
        } catch (e: CancellationException) {
            throw e
        } catch (e : Exception) {
            //서버가 꺼져 있거나 네트워크 오류: 잠시 뒤 다시 시도한다(WorkManager의 백오프)
            Log.w(TAG, "비 예보 확인 실패", e)
            Result.retry()
        }
    }

    private companion object {
        const val TAG = "RainCheckWorker"
        const val FORECAST_DAYS = 3L
    }
}