package com.shp.tripvision.ui.routedetail

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.core.net.toUri
import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.Place


private const val NAVER_MAP_PACKAGE = "com.nhn.android.nmap"


//네이버 지도 앱에서 대중교통 길찾기를 연다.
//앱이 없으면 플레이 스토어로 연결한다.
//실제 경로, 이동시간은 이 앱이 계산하지 않는다. (추후 개선 예정)

fun openNaverTransitRoute(context: Context, from: NamedPoint, to: NamedPoint) {
    val route = Uri.Builder()
        .scheme("nmap").authority("route").path("/public")
        .appendQueryParameter("slat", from.lat.toString())
        .appendQueryParameter("slng", from.lon.toString())
        .appendQueryParameter("sname", from.name)
        .appendQueryParameter("dlat", to.lat.toString())
        .appendQueryParameter("dlng", to.lon.toString())
        .appendQueryParameter("dname", to.name)
        .appendQueryParameter("appname", context.packageName)
        .build()
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, route))
    } catch (e: ActivityNotFoundException) {
        openStore(context)
    }
}


private fun openStore(context: Context) {
    try {
        context.startActivity(
            Intent(
                Intent.ACTION_VIEW,
                "market://details?id=$NAVER_MAP_PACKAGE".toUri()
            )
        )
    } catch (e: ActivityNotFoundException) {
        // 플레이 스토어 앱도 없으면 웹으로
        context.startActivity(
            Intent(
                Intent.ACTION_VIEW,
                "https://play.google.com/store/apps/details?id=$NAVER_MAP_PACKAGE".toUri()
            )
        )
    }
}

//길찾기의 한쪽 끝 (장소 또는 출발지·도착지)
data class NamedPoint(val name: String, val lat: Double, val lon: Double)

fun Place.toNamedPoint() = NamedPoint(title, lat, lon)
fun Endpoint.toNamedPoint() = NamedPoint(name, lat, lon)