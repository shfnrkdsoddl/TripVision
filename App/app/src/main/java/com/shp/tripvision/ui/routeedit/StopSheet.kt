package com.shp.tripvision.ui.routeedit

import androidx.compose.foundation.gestures.snapping.rememberSnapFlingBehavior
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.ui.util.toShortDate
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.filter
import java.time.LocalDate
import kotlin.math.abs


private val STAY_CHIPS = listOf(30, 60, 90, 120, 180)
private val STAY_OPTIONS = (1..48).map { it * 10 }     // 10분 ~ 8시간, 10분 단위
private val WHEEL_ITEM_HEIGHT = 48.dp
private const val WHEEL_VISIBLE = 5                      // 홀수: 가운데 한 칸 + 위아래 두 칸씩

/** 90 → "1시간 30분", 60 → "1시간", 40 → "40분" */
internal fun stayText(minutes: Int): String = when {
    minutes < 60 -> "${minutes}분"
    minutes % 60 == 0 -> "${minutes / 60}시간"
    else -> "${minutes / 60}시간 ${minutes % 60}분"
}

//장소 줄을 누르면 여는 시트 (12-13 결정 9, T3): 머무는 시간(칩 + 휠)과 다른 날로 옮기기
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StopSheet(
    stop: RouteStop,
    otherDays: List<Pair<Int, LocalDate>>,      // (N일차, 날짜). 지금 날은 빠져 있다
    onStayChange: (Int) -> Unit,
    onMoveToDay: (LocalDate) -> Unit,
    onDismiss: () -> Unit
) {
    var minutes by rememberSaveable(stop.id) { mutableIntStateOf(stop.stayMinutes) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(start = 24.dp, end = 24.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Text(stop.place.title, style = MaterialTheme.typography.titleLarge)
            Text("머무는 시간", style = MaterialTheme.typography.titleSmall)
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(STAY_CHIPS) { m ->
                    FilterChip(
                        selected = minutes == m,
                        onClick = { minutes = m },
                        label = { Text(stayText(m)) })
                }
            }
            MinutesWheel(value = minutes, onValueChange = {minutes = it}, modifier = Modifier.fillMaxWidth())
            Button(
                onClick = {
                    if(minutes!=stop.stayMinutes) onStayChange(minutes)
                    onDismiss()
                },
                modifier = Modifier.fillMaxWidth()
            ) { Text("확인") }
            if (otherDays.isNotEmpty()) {
                HorizontalDivider()
                Text("다른 날로 옮기기 (그날 맨 끝에 붙습니다)", style = MaterialTheme.typography.titleSmall)
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(otherDays) { (number, date) ->
                        AssistChip(
                            onClick = {
                                onMoveToDay(date)
                                onDismiss()
                            },
                            label = { Text("${number}일차 ${date.toShortDate()}") }
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun MinutesWheel(value: Int, onValueChange: (Int) -> Unit, modifier: Modifier = Modifier) {
    val listState = rememberLazyListState(initialFirstVisibleItemIndex = nearestIndex(value))
    val currentOnValueChange by rememberUpdatedState(onValueChange)

    // 칩으로 값이 바뀌면 그 칸으로 굴린다
    LaunchedEffect(value) {
        val target = nearestIndex(value)
        if (listState.centerIndex() != target) listState.animateScrollToItem(target)
    }
    // 스크롤이 멈추면 가운데 칸의 값을 알린다 (처음 한 번은 건너뜀)
    LaunchedEffect(listState) {
        snapshotFlow { listState.isScrollInProgress }
            .drop(1)
            .filter { inProgress -> !inProgress }
            .collect { currentOnValueChange(STAY_OPTIONS[listState.centerIndex()]) }
    }

    Box(modifier.height(WHEEL_ITEM_HEIGHT * WHEEL_VISIBLE), contentAlignment = Alignment.Center) {
        // 가운데 칸 배경
        Surface(
            color = MaterialTheme.colorScheme.secondaryContainer,
            shape = MaterialTheme.shapes.medium,
            modifier = Modifier
                .fillMaxWidth()
                .height(WHEEL_ITEM_HEIGHT)
        ) { }
        LazyColumn(
            state = listState,
            flingBehavior = rememberSnapFlingBehavior(listState),
            contentPadding = PaddingValues(vertical = WHEEL_ITEM_HEIGHT * (WHEEL_VISIBLE / 2)),
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.fillMaxSize()
        ) {
            items(STAY_OPTIONS) { m ->
                Box(
                    contentAlignment = Alignment.Center,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(WHEEL_ITEM_HEIGHT)
                ) {
                    Text(stayText(m), style = MaterialTheme.typography.titleMedium)
                }
            }
        }
    }

}

private fun nearestIndex(value: Int): Int =
    STAY_OPTIONS.indices.minBy { abs(STAY_OPTIONS[it] - value) }

//보이는 칸 중 가운데에 가장 가까운 칸. 칸 위치(offset)는 위쪽 여백 뒤부터 재므로, 보이는 영역의 가운데도 같은 기준으로 잰다
private fun LazyListState.centerIndex(): Int {
    val info = layoutInfo
    val center = (info.viewportStartOffset + info.viewportEndOffset) / 2
    return info.visibleItemsInfo.minByOrNull { abs(it.offset + it.size / 2 - center) }?.index
        ?: firstVisibleItemIndex
}