package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.ui.component.PlaceImage
import com.shp.tripvision.ui.component.TripVisionTopBar
import com.shp.tripvision.ui.util.alertSummary
import com.shp.tripvision.ui.util.toShortDate
import com.shp.tripvision.ui.util.toTime
import java.time.LocalDate
import java.time.temporal.ChronoUnit

@Composable
fun RouteDetailScreen(
    onBackClick: () -> Unit,
    viewModel: RouteDetailViewModel = hiltViewModel(),
    onEditClick: (Long) -> Unit
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    //ViewModel이 보낸 메시지를 하나씩 받아 스낵바로 보여 준다. showSnackbar는 사라질 때까지 기다린다
    LaunchedEffect(viewModel) {
        viewModel.messages.collect { snackbarHostState.showSnackbar(it) }
    }
    RouteDetailContent(
        uiState = uiState,
        snackbarHostState = snackbarHostState,
        onBackClick = onBackClick,
        onEditClick = onEditClick,
        onRecommendClick = viewModel::requestRecommendation
    )
    RecommendSheet(
        state = uiState.recommend,
        onRetry = viewModel::requestRecommendation,
        onApply = viewModel::applyAlternative,
        onReject = viewModel::startReject,
        onSubmitReject = viewModel::rejectRecommendation,
        onDismiss = viewModel::dismissRecommendation
    )
}

@Composable
private fun RouteDetailContent(
    uiState: RouteDetailUiState,
    snackbarHostState: SnackbarHostState,
    onBackClick: () -> Unit,
    onEditClick: (Long) -> Unit,
    onRecommendClick: (RouteStop) -> Unit
) {
    Scaffold(
        snackbarHost = { SnackbarHost(snackbarHostState) },
        topBar = {
            TripVisionTopBar(
                title = uiState.route?.title.orEmpty(),
                onBackClick = onBackClick,
                actions = {
                    uiState.route?.let { route ->
                        TextButton(onClick = { onEditClick(route.id) }) { Text("편집") }
                    }
                }
            )
        }
    ) { innerPadding ->
        when {
            uiState.isLoading -> CenterBox(innerPadding) { CircularProgressIndicator() }
            uiState.route == null -> CenterBox(innerPadding) { Text("경로를 찾을 수 없습니다.") }
            uiState.route.stops.isEmpty() -> CenterBox(innerPadding) { Text("아직 추가한 장소가 없습니다.") }
            else -> RouteDays(
                route = uiState.route,
                weather = uiState.weather,
                modifier = Modifier.padding(innerPadding),
                onRecommendClick = onRecommendClick
            )
        }

    }
}

@Composable
private fun CenterBox(innerPadding: PaddingValues, content: @Composable () -> Unit) {
    Box(
        modifier = Modifier
            .fillMaxSize()
            .padding(innerPadding),
        contentAlignment = Alignment.Center
    ) {
        content()
    }
}

/** 시작일이 1일차다. 장소가 없는 날은 칩이 없어서 번호가 건너뛸 수 있다 */
private fun dayNumber(startDate: LocalDate, date: LocalDate): Long =
    ChronoUnit.DAYS.between(startDate, date) + 1

@Composable
private fun RouteDays(
    route: Route,
    weather: WeatherState,
    modifier: Modifier,
    onRecommendClick: (RouteStop) -> Unit
) {
    val days = route.stops
        .sortedBy { it.order }
        .groupBy { it.visitAt.toLocalDate() }
        .toSortedMap()
        .toList()
    var selectedDay by rememberSaveable { mutableIntStateOf(0) }
    val dayIndex = selectedDay.coerceIn(0, (days.size - 1).coerceAtLeast(0))

    Column(modifier = modifier.fillMaxSize()) {
        Row(
            modifier = Modifier.padding(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            days.forEachIndexed { index, (date, _) ->
                FilterChip(
                    selected = index == dayIndex,
                    onClick = { selectedDay = index },
                    label = { Text("${dayNumber(route.startDate, date)}일차 ${date.toShortDate()}") }
                )
            }
        }
        val stops = days.getOrNull(dayIndex)?.second.orEmpty()
        val context = LocalContext.current
        val warningStop = stops.firstOrNull { stop ->
            weather.byStop[stop.id]?.isWarning == true
        }
        //지도를 만지는 동안은 목록 스크롤을 끈다.
        //GoogleMap은 안쪽 Android View라 Compose 중첩 스크롤에 참여하지 못해, 세로 끌기를 LazyColumn이 먼저 가져간다.
        var touchingMap by remember { mutableStateOf(false) }
        //지도도 목록의 첫 항목으로 넣어 페이지 전체가 함께 스크롤되게 한다 (장소가 많은 날 목록이 답답하지 않게)
        LazyColumn(userScrollEnabled = !touchingMap) {
            item(key = "map") {
                RouteMap(
                    stops = stops,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(220.dp)
                        .padding(16.dp)
                        .pointerInput(Unit) {
                            //Initial 단계에서 보기만 하고 소비하지 않아 지도도 같은 터치를 그대로 받는다
                            awaitEachGesture {
                                awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                                touchingMap = true
                                try {
                                    do {
                                        val event = awaitPointerEvent(PointerEventPass.Initial)
                                    } while (event.changes.any { it.pressed })
                                } finally {
                                    touchingMap = false
                                }
                            }
                        }
                )
            }
            if (warningStop != null) {
                item(key = "weather-banner") {
                    WeatherBanner(
                        stop = warningStop,
                        weather = weather.byStop.getValue(warningStop.id),
                        onRecommendClick = { onRecommendClick(warningStop) }
                    )
                }
            }
            if (weather.status == WeatherStatus.FAILED) {
                item(key = "weather-failed") {
                    Text(
                        "날씨를 확인하지 못했습니다.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp)
                    )
                }
            }
            itemsIndexed(stops, key = { _, stop -> stop.id }) { index, stop ->
                val next = stops.getOrNull(index + 1)
                TimelineStop(
                    number = index + 1,
                    stop = stop,
                    weather = weather.byStop[stop.id],
                    isFirst = index == 0,
                    isLast = next == null,
                    onChangeClick = { onRecommendClick(stop) },
                    onDirectionsClick = next?.let {
                        {
                            openNaverTransitRoute(
                                context,
                                stop.place,
                                it.place
                            )
                        }
                    }
                )
            }
        }
    }
}

//타임라인 치수. 세로선 x 위치와 번호 원 위치를 계산할 때 같이 쓴다
private val TimeWidth = 52.dp
private val RailWidth = 36.dp
private val PinSize = 26.dp
private val PinTop = 14.dp

@Composable
private fun TimelineStop(
    number: Int,
    stop: RouteStop,
    weather: StopWeather?,
    isFirst: Boolean,
    isLast: Boolean,
    onChangeClick: () -> Unit,
    onDirectionsClick: (() -> Unit)?
) {
    val lineColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.4f)
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp)
            .drawBehind {
                val x = (TimeWidth + RailWidth / 2).toPx()
                val pinCenter = (PinTop + PinSize / 2).toPx()
                val top = if (isFirst) pinCenter else 0f
                val bottom = if (isLast) pinCenter else size.height
                drawLine(lineColor, Offset(x, top), Offset(x, bottom), strokeWidth = 2.dp.toPx())
            }
    ) {
        Text(
            text = stop.visitAt.toTime(),
            style = MaterialTheme.typography.labelLarge,
            modifier = Modifier
                .width(TimeWidth)
                .padding(top = PinTop + 4.dp)
        )
        Box(
            modifier = Modifier
                .width(RailWidth)
                .padding(top = PinTop),
            contentAlignment = Alignment.TopCenter
        ) {
            Box(
                modifier = Modifier
                    .size(PinSize)
                    .background(MaterialTheme.colorScheme.primary, CircleShape),
                contentAlignment = Alignment.Center
            ) {
                Text(
                    text = "$number",
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onPrimary
                )
            }
        }
        Column(
            modifier = Modifier
                .weight(1f)
                .padding(top = 8.dp)
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                PlaceImage(
                    url = stop.place.image,
                    fallbackText = stop.place.title,
                    modifier = Modifier
                        .size(56.dp)
                        .clip(MaterialTheme.shapes.medium)
                )
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .padding(horizontal = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(
                        text = stop.place.title,
                        style = MaterialTheme.typography.titleSmall,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis
                    )
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = stop.place.contentType.label,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        WeatherTag(weather)
                    }
                }
                TextButton(onClick = onChangeClick) { Text("바꾸기") }
            }
            if (onDirectionsClick != null) {
                TextButton(onClick = onDirectionsClick) {
                    Text("길찾기 ›", style = MaterialTheme.typography.labelMedium)
                }
            } else {
                Spacer(Modifier.height(16.dp))
            }
        }
    }
}


//경고(비·눈·폭염·한파)면 빨간 칩, 아니면 강수확률을 회색 글자로
@Composable
private fun WeatherTag(weather: StopWeather?) {
    val label = weather?.label() ?: return
    if (weather.isWarning) {
        Surface(
            color = MaterialTheme.colorScheme.errorContainer,
            contentColor = MaterialTheme.colorScheme.onErrorContainer,
            shape = MaterialTheme.shapes.small
        ) {
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
            )
        }
    } else {
        Text(
            text = label,
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

private fun StopWeather.label(): String? {
    if (!forecastAvailable) return null
    if (alerts.isNotEmpty()) return alertSummary()
    return "강수 ${probability?.let { "$it%" }.orEmpty()}".trim()
}

@Composable
private fun WeatherBanner(stop: RouteStop, weather: StopWeather, onRecommendClick: () -> Unit) {
    Card(
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.inverseSurface,
            contentColor = MaterialTheme.colorScheme.inverseOnSurface
        ),
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 8.dp)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Text("날씨 경고", style = MaterialTheme.typography.labelMedium)
            Text(
                "${stop.visitAt.toTime()} ${stop.place.title}에 ${weather.alertSummary()} 예보",
                style = MaterialTheme.typography.titleMedium
            )
            Text("야외 장소", style = MaterialTheme.typography.bodySmall)
            Button(
                onClick = onRecommendClick,
                colors = ButtonDefaults.buttonColors(
                    containerColor = MaterialTheme.colorScheme.inverseOnSurface,
                    contentColor = MaterialTheme.colorScheme.inverseSurface
                )
            ) {
                Text("대체지 추천 받기")
            }
        }
    }
}
