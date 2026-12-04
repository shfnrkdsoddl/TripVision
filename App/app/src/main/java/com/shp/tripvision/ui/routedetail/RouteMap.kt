package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.unit.dp
import com.google.android.gms.maps.CameraUpdateFactory
import com.google.android.gms.maps.model.CameraPosition
import com.google.android.gms.maps.model.Dash
import com.google.android.gms.maps.model.Gap
import com.google.android.gms.maps.model.LatLng
import com.google.android.gms.maps.model.LatLngBounds
import com.google.maps.android.compose.GoogleMap
import com.google.maps.android.compose.MapUiSettings
import com.google.maps.android.compose.MarkerComposable
import com.google.maps.android.compose.Polyline
import com.google.maps.android.compose.rememberCameraPositionState
import com.google.maps.android.compose.rememberUpdatedMarkerState
import com.shp.tripvision.data.model.RouteStop

// 지도에 하루치 장소를 번호 핀과 점선으로 표시
// 다른 지도 SDK로 변경시 이 파일만 변경하면 되도록, 밖에서는 RouteStop만 받는다.
private val BUSAN_CITY_HALL = LatLng(35.1798, 129.0750)

@Composable
fun RouteMap(stops: List<RouteStop>, modifier: Modifier = Modifier) {
    val points = stops.map { LatLng(it.place.lat, it.place.lon) }
    val cameraState = rememberCameraPositionState {
        position = CameraPosition.fromLatLngZoom(points.firstOrNull() ?: BUSAN_CITY_HALL, 13f)
    }
    var mapLoaded by remember { mutableStateOf(false) }

    //일차가 바뀌면 그날 장소가 모두 보이게 카메라 맞춤.
    //newLatLngBounds 지도 크기를 알아야 해서, 지도가 로드 된 뒤(mapLoaded)에만 부른다.
    LaunchedEffect(points, mapLoaded) {
        if (!mapLoaded || points.isEmpty()) return@LaunchedEffect
        val update = if (points.size == 1) {
            CameraUpdateFactory.newLatLngZoom(points.first(), 15f)
        } else {
            val bounds = LatLngBounds.builder().apply { points.forEach(::include) }.build()
            CameraUpdateFactory.newLatLngBounds(bounds, 120)
        }
        cameraState.animate(update, durationMs = 500)
    }
    GoogleMap(
        modifier = modifier,
        cameraPositionState = cameraState,
        uiSettings = MapUiSettings(zoomControlsEnabled = false, mapToolbarEnabled = false),
        onMapLoaded = { mapLoaded = true }
    ) {
        if (points.size >= 2) {
            Polyline(
                points = points,
                color = MaterialTheme.colorScheme.primary,
                width = 8f,
                pattern = listOf(Dash(30f), Gap(20f))
            )
        }
        //일차를 바꿔 목록이 달라져도 핀 상태가 몇 번째가 아니라 어느 장소에 붙는다.
        stops.forEachIndexed { index, stop ->
            key(stop.id){
                val number = index + 1
                MarkerComposable(
                    stop.id, number,
                    state = rememberUpdatedMarkerState(position = points[index]),
                    title = stop.place.title,
                    anchor = Offset(0.5f, 0.5f)
                ) {
                    NumberPin(number)
                }
            }
        }
    }
}

@Composable
private fun NumberPin(number: Int) {
    Box(
        modifier = Modifier
            .size(28.dp)
            .background(MaterialTheme.colorScheme.primary, CircleShape),
        contentAlignment = Alignment.Center
    ) {
        Text(
            "$number",
            color = MaterialTheme.colorScheme.onPrimary,
            style = MaterialTheme.typography.labelLarge
        )
    }
}