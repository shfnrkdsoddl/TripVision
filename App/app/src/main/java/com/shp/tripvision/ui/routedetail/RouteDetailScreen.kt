package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.model.StopWeather
import com.shp.tripvision.ui.component.TripVisionTopBar
import com.shp.tripvision.ui.theme.MyApplicationTheme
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
    RouteDetailContent(
        uiState = uiState,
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
    onBackClick: () -> Unit,
    onEditClick: (Long) -> Unit,
    onRecommendClick: (RouteStop) -> Unit
) {
    Scaffold(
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
        val rainyStop = stops.firstOrNull { stop ->
            weather.byStop[stop.id]?.let { it.isRain && it.isOutdoor } == true
        }
        RouteMap(
            stops = stops,
            modifier = Modifier
                .fillMaxWidth()
                .height(220.dp)
                .padding(16.dp)
        )
        LazyColumn {
            if (rainyStop != null) {
                item(key = "rain-banner") {
                    RainBanner(
                        stop = rainyStop,
                        weather = weather.byStop.getValue(rainyStop.id),
                        onRecommendClick = { onRecommendClick(rainyStop) }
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
                if (index > 0) {
                    val prev = stops[index - 1]
                    TextButton(
                        onClick = { openNaverTransitRoute(context, prev.place, stop.place) },
                        modifier = Modifier.padding(horizontal = 8.dp)
                    ) {
                        Text("↓ 길찾기 (네이버 지도)")
                    }
                }
                StopItem(
                    index + 1,
                    stop,
                    weather.byStop[stop.id],
                    onChangeClick = { onRecommendClick(stop) })
                HorizontalDivider()
            }
        }
    }
}

@Composable
private fun StopItem(
    number: Int,
    stop: RouteStop,
    weather: StopWeather?,
    onChangeClick: () -> Unit
) {
    val isRainWarning = weather != null && weather.isRain && weather.isOutdoor
    ListItem(
        headlineContent = { Text("$number. ${stop.visitAt.toTime()} ${stop.place.title}") },
        supportingContent = {
            Text(
                text = listOfNotNull(
                    stop.place.contentType.label,
                    weather?.label()
                ).joinToString(" · "),
                color = if (isRainWarning) MaterialTheme.colorScheme.error else Color.Unspecified
            )
        },
        trailingContent = {
            TextButton(onClick = onChangeClick) { Text("바꾸기") }
        }
    )
}

private fun StopWeather.label(): String? {
    if (!forecastAvailable) return null
    val pop = probability?.let { "$it%" }.orEmpty()
    return if (isRain) "${precipitation?.takeIf { it != "없음" } ?: "비"} $pop".trim() else "강수 $pop".trim()
}

@Composable
private fun RainBanner(stop: RouteStop, weather: StopWeather, onRecommendClick: () -> Unit) {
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
            Text("비 예보", style = MaterialTheme.typography.labelMedium)
            Text(
                "${stop.visitAt.toTime()} ${stop.place.title}에 비 예보",
                style = MaterialTheme.typography.titleMedium
            )
            Text(
                listOfNotNull(
                    weather.probability?.let { "강수확률 $it%" },
                    weather.precipitation?.takeIf { it != "없음" }?.let { "강수형태 $it" },
                    "야외 장소"
                ).joinToString(" · "),
                style = MaterialTheme.typography.bodySmall
            )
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

@Preview(showBackground = true)
@Composable
private fun RouteDetailNotFoundPreview() {
    MyApplicationTheme {
        RouteDetailContent(
            RouteDetailUiState(isLoading = false),
            onBackClick = {},
            onEditClick = {},
            onRecommendClick = {})
    }
}