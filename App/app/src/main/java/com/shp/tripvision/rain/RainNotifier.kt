package com.shp.tripvision.rain

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.shp.tripvision.MainActivity
import com.shp.tripvision.R
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.ui.util.toShortDate
import com.shp.tripvision.ui.util.toTime

//비 예보 알림. 채널은 Android 8+에서 알림을 보내기 전에 한 번 만들어야 한다(같은 id로 다시 만들어도 무시된다)
object RainNotifier {
    private const val CHANNEL_ID = "rain_alert"

    fun createChannel(context: Context) {
        val channel =
            NotificationChannel(CHANNEL_ID, "비 예보", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "여행 경로의 야외 장소에 비 예보가 있을 때 알립니다"
            }
        context.getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    fun notify(
        context: Context,
        route: Route,
        stop: RouteStop,
        weather: StopWeather,
        rainyCount: Int
    ): Boolean {
        //Android 13+는 사용자가 허용해야 알림을 보낼 수 있다. 허용 전이면 보내지 않고 false
        //(false면 알린 것으로 기록하지 않아, 나중에 허용하면 그때 알린다)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) return false
        val detail = listOfNotNull(
            weather.precipitation,
            weather.probability?.let { "강수확률 $it%" }).joinToString ( ", " )
        val more = if (rainyCount > 1) " 외 ${rainyCount - 1}곳" else ""
        val text = "${
            stop.visitAt.toLocalDate().toShortDate()
        } ${stop.visitAt.toTime()} ${stop.place.title}$more ($detail). " + "실내 대체지를 확인해 보세요."

        //누르면 앱을 연다 (경로 상세로 바로 가는 것은 다음 단계)
        val openApp = PendingIntent.getActivity(
            context, route.id.toInt(),
            Intent(context, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification_rain)
            .setContentTitle("비 예보: ${route.title}")
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openApp)
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(context).notify(route.id.toInt(), notification)
        return true
    }

}