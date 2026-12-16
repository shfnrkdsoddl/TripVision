package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.google.android.gms.maps.CameraUpdateFactory
import com.google.android.gms.maps.model.CameraPosition
import com.google.android.gms.maps.model.Dash
import com.google.android.gms.maps.model.Gap
import com.google.android.gms.maps.model.LatLng
import com.google.android.gms.maps.model.LatLngBounds
import com.google.maps.android.compose.GoogleMap
import com.google.maps.android.compose.GoogleMapComposable
import com.google.maps.android.compose.MapUiSettings
import com.google.maps.android.compose.MarkerComposable
import com.google.maps.android.compose.Polyline
import com.google.maps.android.compose.rememberCameraPositionState
import com.google.maps.android.compose.rememberUpdatedMarkerState
import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.GeoPoint
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteLeg
import com.shp.tripvision.data.model.TravelMode

// 지도에 하루치 장소(번호 핀), 출발지·도착지(네모 핀), 구간 길(색 선)을 표시
// 다른 지도 SDK로 변경시 이 파일만 변경하면 되도록, 밖에서는 RouteDay만 받는다.
private val BUSAN_CITY_HALL = LatLng(35.1798, 129.0750)

@Composable
fun RouteMap(day: RouteDay, modifier: Modifier = Modifier) {
    val stops = day.stops
    val stopPoints = stops.map { LatLng(it.place.lat, it.place.lon) }
    val pins = endpointPins(day.start, day.end)
    //계산된 날은 구간마다 실제 길(서버 path), 계산 전에는 출발지 → 장소들 → 도착지 직선 점선
    val legs = if (day.needsCalc) emptyList() else day.legs
    val straightPoints = listOfNotNull(day.start?.toLatLng()) + stopPoints + listOfNotNull(day.end?.toLatLng())
    //카메라는 핀과 실제 길이 모두 들어오게 (길이 핀 바깥으로 돌아가는 경우가 있다)
    val boundsPoints = straightPoints + legs.flatMap { leg -> leg.path.map { it.toLatLng() } }
    val cameraState = rememberCameraPositionState {
        position = CameraPosition.fromLatLngZoom(boundsPoints.firstOrNull() ?: BUSAN_CITY_HALL, 13f)
    }
    var mapLoaded by remember { mutableStateOf(false) }

    //일차가 바뀌면 그날 출발지·장소·도착지와 길이 모두 보이게 카메라 맞춤.
    //newLatLngBounds 지도 크기를 알아야 해서, 지도가 로드 된 뒤(mapLoaded)에만 부른다.
    LaunchedEffect(boundsPoints, mapLoaded) {
        if (!mapLoaded || boundsPoints.isEmpty()) return@LaunchedEffect
        val update = if (boundsPoints.distinct().size == 1) {
            CameraUpdateFactory.newLatLngZoom(boundsPoints.first(), 15f)
        } else {
            val bounds = LatLngBounds.builder().apply { boundsPoints.forEach(::include) }.build()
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
        if (legs.isEmpty()) {
            if (straightPoints.size >= 2) {
                Polyline(
                    points = straightPoints,
                    color = MaterialTheme.colorScheme.primary,
                    width = 8f,
                    pattern = listOf(Dash(30f), Gap(20f))
                )
            }
        } else {
            legs.forEach { leg ->
                when (leg.mode) {
                    TravelMode.WALK -> WalkLegLine(leg, legColor(leg.order))
                    TravelMode.TRANSIT -> TransitLegLine(leg, legColor(leg.order))
                }
            }
        }
        //일차를 바꿔 목록이 달라져도 핀 상태가 몇 번째가 아니라 어느 장소에 붙는다.
        stops.forEachIndexed { index, stop ->
            key(stop.id) {
                val number = index + 1
                MarkerComposable(
                    stop.id, number,
                    state = rememberUpdatedMarkerState(position = stopPoints[index]),
                    title = stop.place.title,
                    anchor = Offset(0.5f, 0.5f)
                ) {
                    NumberPin(number)
                }
            }
        }
        pins.forEach { pin ->
            key(pin.endpoint.id) {
                MarkerComposable(
                    pin.endpoint.id, pin.label,
                    state = rememberUpdatedMarkerState(position = pin.endpoint.toLatLng()),
                    title = pin.endpoint.name,
                    anchor = Offset(0.5f, 0.5f)
                ) {
                    EndpointBadge(pin.label)
                }
            }
        }
    }
}

private fun Endpoint.toLatLng() = LatLng(lat, lon)

private fun GeoPoint.toLatLng() = LatLng(lat, lon)

//도보 구간: OSRM 길 모양을 점선으로 (12-13 결정 5-⑥, L4)
@Composable
@GoogleMapComposable
private fun WalkLegLine(leg: RouteLeg, color: Color) {
    if (leg.path.size < 2) return
    Polyline(
        points = leg.path.map { it.toLatLng() },
        color = color,
        width = 10f,
        pattern = listOf(Dash(20f), Gap(15f))
    )
}

//대중교통 구간: 카카오 노선 좌표 + 정류장까지 걷는 조각(OSRM)을 실선으로 (12-14 세부 1, K2)
//약관 문제가 되면 이 함수만 양 끝 직선(path.first() → path.last())으로 바꾸면 된다
@Composable
@GoogleMapComposable
private fun TransitLegLine(leg: RouteLeg, color: Color) {
    if (leg.path.size < 2) return
    Polyline(
        points = leg.path.map { it.toLatLng() },
        color = color,
        width = 12f
    )
}

//출발·도착 표시: 장소의 동그라미 번호와 구별되게 네모 + 글자 ("출", "도", "출·도")
@Composable
fun EndpointBadge(label: String, modifier: Modifier = Modifier) {
    Box(
        modifier = modifier
            .heightIn(min = 28.dp)
            .widthIn(min = 28.dp)
            .background(MaterialTheme.colorScheme.tertiary, RoundedCornerShape(6.dp))
            .padding(horizontal = 4.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(label, color = MaterialTheme.colorScheme.onTertiary, style = MaterialTheme.typography.labelMedium)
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