package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.data.model.TravelMode
import com.shp.tripvision.ui.component.PlaceImage
import com.shp.tripvision.ui.component.TripVisionTopBar
import com.shp.tripvision.ui.util.alertSummary
import com.shp.tripvision.ui.util.toShortDate
import com.shp.tripvision.ui.util.toTime
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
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
        onRecommendClick = viewModel::requestRecommendation,
        onLegModeChange = viewModel::changeLegMode,
        onRecalculate = viewModel::recalculateDay,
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
    onRecommendClick: (RouteStop) -> Unit,
    onLegModeChange: (LocalDate, Int, TravelMode?) -> Unit,
    onRecalculate: (LocalDate) -> Unit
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
            uiState.route.allStops.isEmpty() -> CenterBox(innerPadding) { Text("아직 추가한 장소가 없습니다.") }
            else -> RouteDays(
                route = uiState.route,
                weather = uiState.weather,
                modifier = Modifier.padding(innerPadding),
                onRecommendClick = onRecommendClick,
                changingLeg = uiState.changingLeg,
                onLegModeChange = onLegModeChange,
                recalculatingDate = uiState.recalculatingDate,
                onRecalculate = onRecalculate,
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

/** 시작일이 1일차다 */
private fun dayNumber(startDate: LocalDate, date: LocalDate): Long =
    ChronoUnit.DAYS.between(startDate, date) + 1

@Composable
private fun RouteDays(
    route: Route,
    weather: WeatherState,
    modifier: Modifier,
    onRecommendClick: (RouteStop) -> Unit,
    changingLeg: Boolean,
    onLegModeChange: (LocalDate, Int, TravelMode?) -> Unit,
    recalculatingDate: LocalDate?,
    onRecalculate: (LocalDate) -> Unit
) {
    val days = route.days
    var selectedDay by rememberSaveable { mutableIntStateOf(0) }
    val dayIndex = selectedDay.coerceIn(0, (days.size - 1).coerceAtLeast(0))

    Column(modifier = modifier.fillMaxSize()) {
        Row(
            modifier = Modifier.padding(horizontal = 16.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            days.forEachIndexed { index, day ->
                FilterChip(
                    selected = index == dayIndex,
                    onClick = { selectedDay = index },
                    label = {
                        Text(
                            "${
                                dayNumber(
                                    route.startDate,
                                    day.date
                                )
                            }일차 ${day.date.toShortDate()}"
                        )
                    }
                )
            }
        }
        val day = days[dayIndex]
        val now = LocalDateTime.now()
        val rows = timelineRows(day, now)
        val notices = dayNotices(day, now)
        //시트를 연 구간(그날 안의 순서). 저장 뒤에도 같은 순서의 새 구간을 찾아 그린다
        var openLegOrder by rememberSaveable(dayIndex) { mutableStateOf<Int?>(null) }
        val stops = day.stops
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
                Column {
                    RouteMap(
                        day = day,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(220.dp)
                            .padding(start = 16.dp, end = 16.dp, top = 16.dp)
                            .pointerInput(Unit) {
                                //Initial 단계에서 보기만 하고 소비하지 않아 지도도 같은 터치를 그대로 받는다
                                awaitEachGesture {
                                    awaitFirstDown(
                                        requireUnconsumed = false,
                                        pass = PointerEventPass.Initial
                                    )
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
                    //도보 길(OSRM)과 출발지 좌표는 OpenStreetMap 데이터라 출처를 표기한다 (ODbL, 12-13 결정 9)
                    Text(
                        "© OpenStreetMap contributors",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier
                            .align(Alignment.End)
                            .padding(end = 16.dp, top = 4.dp, bottom = 8.dp)
                    )
                }
            }
            //근거 없는 시각을 보여 주지 않는다 (12-16). "다시 계산" 버튼은 7-4에서
            if (notices.isNotEmpty()) {
                item(key = "notices") {
                    DayNotices(
                        notices = notices,
                        recalculating = recalculatingDate == day.date,
                        onRecalculate = { onRecalculate(day.date) }
                    )
                }
            }
            if (warningStop != null) {
                item(key = "weather-banner") {
                    WeatherBanner(
                        stop = warningStop,
                        time = rows.filterIsInstance<StopRow>()
                            .firstOrNull { it.stop.id == warningStop.id }?.time,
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
            itemsIndexed(rows, key = { _, row -> row.key }) { index, row ->
                val isFirst = index == 0
                val isLast = index == rows.lastIndex
                when (row) {
                    is EndpointRow -> TimelineEndpoint(row, isFirst, isLast)
                    is LegRow -> TimelineLeg(row = row, onClick = { openLegOrder = row.leg.order })
                    is StopRow -> TimelineStop(
                        number = row.number,
                        stop = row.stop,
                        time = row.time,
                        weather = weather.byStop[row.stop.id],
                        isFirst = isFirst,
                        isLast = isLast,
                        onChangeClick = { onRecommendClick(row.stop) },
                        onDirectionsClick = row.directionsTo?.let { to ->
                            { openNaverTransitRoute(context, row.stop.place.toNamedPoint(), to) }
                        }
                    )
                }
            }
        }
        openLegOrder?.let { order ->
            val row = rows.filterIsInstance<LegRow>().firstOrNull { it.leg.order == order }
            if (row != null) {
                LegSheet(
                    row = row,
                    changing = changingLeg,
                    onModeChange = { mode -> onLegModeChange(day.date, order, mode) },
                    onDirectionsClick = { openNaverTransitRoute(context, row.from, row.to) },
                    onDismiss = { openLegOrder = null },
                )
            }
        }
    }
}

//지도 아래 안내 줄 (12-16 7-4). 계산 실패·오래된 정보면 "다시 계산"
@Composable
private fun DayNotices(notices: List<DayNotice>, recalculating: Boolean, onRecalculate: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        notices.forEach { notice ->
            Text(
                noticeText(notice),
                style = MaterialTheme.typography.bodySmall,
                color = if (notice is Overdue) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        if (notices.any { it.canRecalculate }) {
            if (recalculating) {
                LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            } else {
                OutlinedButton(onClick = onRecalculate) { Text("다시 계산") }
            }
        }
    }
}

//타임라인 치수. 세로선 x 위치와 번호 원 위치를 계산할 때 같이 쓴다
private val TimeWidth = 52.dp
private val RailWidth = 36.dp
private val PinSize = 26.dp
private val PinTop = 14.dp


//타임라인 세로선. 첫 줄은 표시(핀) 가운데부터, 마지막 줄은 표시 가운데까지, 나머지는 줄 높이 전체
private fun Modifier.timelineRail(color: Color, isFirst: Boolean, isLast: Boolean): Modifier =
    drawBehind {
        val x = (TimeWidth + RailWidth / 2).toPx()
        val pinCenter = (PinTop + PinSize / 2).toPx()
        val top = if (isFirst) pinCenter else 0f
        val bottom = if (isLast) pinCenter else size.height
        drawLine(color, Offset(x, top), Offset(x, bottom), strokeWidth = 2.dp.toPx())
    }

//출발·도착 줄 (W1과 같은 구조): 시각 | 네모 표시 | 이름·종류
@Composable
private fun TimelineEndpoint(row: EndpointRow, isFirst: Boolean, isLast: Boolean) {
    val lineColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.4f)
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp)
            .timelineRail(lineColor, isFirst, isLast)
    ) {
        Text(
            text = row.time?.toTime() ?: "—",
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
            EndpointBadge(if (row.isStart) "출" else "도")
        }
        Column(
            modifier = Modifier
                .weight(1f)
                .padding(start = 12.dp, top = PinTop, bottom = 16.dp)
        ) {
            Text(row.endpoint.name, style = MaterialTheme.typography.titleSmall)
            row.endpoint.category?.let {
                Text(
                    it,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            row.deadline?.let { deadline ->
                val overdue = row.overdueMinutes
                Text(
                    "마감 ${deadline.toTime()}" + (overdue?.let { " · ${it}분 늦음" } ?: ""),
                    style = MaterialTheme.typography.bodySmall,
                    color = if (overdue != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

//구간 한 줄 (12-13 결정 9): "대중교통 66분 · 환승 1 · 1,550원". 누르면 구간 시트(V2)
@Composable
private fun TimelineLeg(row: LegRow, onClick: () -> Unit) {
    val lineColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.4f)
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp)
            .timelineRail(
                legColor(row.leg.order), isFirst = false, isLast = false,
                width = 4.dp, dashed = row.leg.mode == TravelMode.WALK
            )
            .padding(vertical = 12.dp)
    ) {
        Spacer(Modifier.width(TimeWidth + RailWidth))
        Text(
            legSummary(row.leg) + if (row.stale) " · 오래된 정보" else "",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier
                .weight(1f)
                .padding(start = 12.dp)
        )
        Text("›", style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.primary)
    }
}

@Composable
private fun TimelineStop(
    number: Int,
    stop: RouteStop,
    time: LocalTime?,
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
            .timelineRail(lineColor, isFirst, isLast)
    ) {
        Text(
            text = time?.toTime() ?: "—",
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
private fun WeatherBanner(
    stop: RouteStop,
    time: LocalTime?,
    weather: StopWeather,
    onRecommendClick: () -> Unit
) {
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
                "${listOfNotNull(time?.toTime(), stop.place.title).joinToString(" ")}에 ${weather.alertSummary()} 예보",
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

//타임라인 세로선. 첫 줄은 표시(핀) 가운데부터, 마지막 줄은 표시 가운데까지, 나머지는 줄 높이 전체
//구간 줄은 구간 색 막대로 굵게 그리고, 도보면 점선 (지도 선과 같은 규칙)
private fun Modifier.timelineRail(
    color: Color,
    isFirst: Boolean,
    isLast: Boolean,
    width: Dp = 2.dp,
    dashed: Boolean = false,
): Modifier = drawBehind {
    val x = (TimeWidth + RailWidth / 2).toPx()
    val pinCenter = (PinTop + PinSize / 2).toPx()
    val top = if (isFirst) pinCenter else 0f
    val bottom = if (isLast) pinCenter else size.height
    drawLine(
        color, Offset(x, top), Offset(x, bottom),
        strokeWidth = width.toPx(),
        pathEffect = if (dashed) PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 4.dp.toPx())) else null
    )
}
