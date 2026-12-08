package com.shp.tripvision.rain

import android.annotation.SuppressLint
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.net.toUri
import com.shp.tripvision.MainActivity
import com.shp.tripvision.R
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.navigation.ROUTE_DEEP_LINK
import com.shp.tripvision.ui.util.alertSummary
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

    //권한은 함수 첫 줄의 needsNotificationPermission으로 확인한다. Lint는 다른 함수 안의 확인을 따라가지 못해 경고만 끈다
    @SuppressLint("MissingPermission")
    fun notify(
        context: Context,
        route: Route,
        stop: RouteStop,
        weather: StopWeather,
        rainyCount: Int
    ): Boolean {
        //Android 13+는 사용자가 허용해야 알림을 보낼 수 있다. 허용 전이면 보내지 않고 false
        //(false면 알린 것으로 기록하지 않아, 나중에 허용하면 그때 알린다)
        if (needsNotificationPermission(context)) return false
        val detail = weather.alertSummary()
        val more = if (rainyCount > 1) " 외 ${rainyCount - 1}곳" else ""
        val text = "${
            stop.visitAt.toLocalDate().toShortDate()
        } ${stop.visitAt.toTime()} ${stop.place.title}$more ($detail). " + "실내 대체지를 확인해 보세요."

        //누르면 그 경로의 상세 화면을 연다. Navigation이 이 주소(딥 링크)를 RouteDetailRoute로 바꿔 이동한다
        val openRoute = PendingIntent.getActivity(
            context, route.id.toInt(),
            Intent(Intent.ACTION_VIEW, "$ROUTE_DEEP_LINK/${route.id}".toUri(), context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val notification = NotificationCompat.Builder(context, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification_rain)
            .setContentTitle("날씨 경고: ${route.title}")
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openRoute)
            .setAutoCancel(true)
            .build()
        NotificationManagerCompat.from(context).notify(route.id.toInt(), notification)
        return true
    }

}