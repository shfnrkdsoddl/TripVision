package com.shp.tripvision.ui.routeedit

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SelectableDates
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimePicker
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.R
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.rain.needsNotificationPermission
import com.shp.tripvision.ui.component.TripVisionTopBar
import com.shp.tripvision.ui.theme.MyApplicationTheme
import com.shp.tripvision.ui.util.toMonthDay
import com.shp.tripvision.ui.util.toShortDate
import com.shp.tripvision.ui.util.toTime
import com.shp.tripvision.ui.util.toUtcMillis
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState
import java.time.Instant
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneOffset

@Composable
fun RouteEditScreen(
    onBackClick: () -> Unit,
    onAddPlaceClick: () -> Unit,
    onSaved: (Long) -> Unit,
    viewModel: RouteEditViewModel
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()

    LaunchedEffect(uiState.savedRouteId) {
        uiState.savedRouteId?.let(onSaved)
    }
    RouteEditContent(
        uiState = uiState,
        onBackClick = onBackClick,
        onTitleChange = viewModel::onTitleChange,
        onStartDateChange = viewModel::onStartDateChange,
        onVisitAtChange = viewModel::onVisitAtChange,
        onRemoveStop = viewModel::removeStop,
        onMoveStop = viewModel::moveStop,
        onAddPlaceClick = onAddPlaceClick,
        onSaveClick = viewModel::save
    )
}

@Composable
private fun RouteEditContent(
    uiState: RouteEditUiState,
    onBackClick: () -> Unit,
    onTitleChange: (String) -> Unit,
    onStartDateChange: (LocalDate) -> Unit,
    onVisitAtChange: (Long, LocalDateTime) -> Unit,
    onRemoveStop: (Long) -> Unit,
    onMoveStop: (Long, Long) -> Unit,
    onAddPlaceClick: () -> Unit,
    onSaveClick: () -> Unit
) {
    var showStartDateDialog by rememberSaveable { mutableStateOf(false) }

    //비 예보 알림 권한은 경로를 저장할 때 묻는다: 경로가 생겨야 알림이 의미가 있어 "왜 필요한지"가 분명한 순간이다 (12-07 결정)
    //허용하든 거절하든 저장은 그대로 한다. 두 번 거절하면 Android가 더 묻지 않고 바로 거절로 돌려준다
    val context = LocalContext.current
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        onSaveClick()
    }

    val listState = rememberLazyListState()
    // 끌고 있는 장소의 날짜. 끄는 동안 다른 날짜의 칸은 끌기 대상에서 뺀다(enabled = false).
    // 뺀 칸은 라이브러리가 자리를 바꿀 후보로 보지 않아, 날짜 경계에서 칸이 튀지 않는다.
    var draggingDate by remember { mutableStateOf<LocalDate?>(null) }
    val reorderState = rememberReorderableLazyListState(listState) { from, to ->
        val fromId = from.key as? Long ?: return@rememberReorderableLazyListState
        val toId = to.key as? Long ?: return@rememberReorderableLazyListState
        onMoveStop(fromId, toId)
    }

    Scaffold(
        topBar = {
            TripVisionTopBar(
                title = if (uiState.isNew) "경로 만들기" else "경로 편집",
                onBackClick = onBackClick,
                actions = {
                    TextButton(
                        onClick = {
                            if (needsNotificationPermission(context)) {
                                permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                            } else {
                                onSaveClick()
                            }
                        },
                        enabled = uiState.canSave
                    ) { Text("저장") }
                }
            )
        }
    ) { innerPadding ->
        LazyColumn(
            state = listState,
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item(key = "title") {
                OutlinedTextField(
                    value = uiState.title,
                    onValueChange = onTitleChange,
                    label = { Text("경로 이름") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
            item(key = "startDate") {
                OutlinedButton(
                    onClick = { showStartDateDialog = true },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("시작일 ${uiState.startDate.toMonthDay()}")
                }
            }
            items(uiState.stops, key = { it.id }) { stop ->
                val date = stop.visitAt.toLocalDate()
                ReorderableItem(
                    reorderState,
                    key = stop.id,
                    enabled = draggingDate == null || draggingDate == date
                ) { isDragging ->
                    Surface(shadowElevation = if (isDragging) 4.dp else 0.dp) {
                        Column {
                            StopEditItem(
                                stop = stop,
                                startDate = uiState.startDate,
                                onVisitAtChange = { onVisitAtChange(stop.id, it) },
                                onRemoveClick = { onRemoveStop(stop.id) },
                                dragHandleModifier = Modifier.draggableHandle(
                                    onDragStarted = { draggingDate = date },
                                    onDragStopped = { draggingDate = null }
                                )
                            )
                            HorizontalDivider()
                        }
                    }
                }

            }
            item(key = "addPlace") {
                OutlinedButton(onClick = onAddPlaceClick, modifier = Modifier.fillMaxWidth()) {
                    Text("+ 장소 추가")
                }
            }
        }
    }
    if (showStartDateDialog) {
        DateDialog(
            date = uiState.startDate,
            onConfirm = { date ->
                onStartDateChange(date)
                showStartDateDialog = false
            },
            onDismiss = { showStartDateDialog = false }
        )
    }
}

@Composable
private fun StopEditItem(
    stop: RouteStop,
    startDate: LocalDate,
    onVisitAtChange: (LocalDateTime) -> Unit,
    onRemoveClick: () -> Unit,
    dragHandleModifier: Modifier
) {
    var showDateDialog by rememberSaveable { mutableStateOf(false) }
    var showTimeDialog by rememberSaveable { mutableStateOf(false) }

    ListItem(
        headlineContent = { Text(stop.place.title) },
        supportingContent = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { showDateDialog = true }) {
                    Text(stop.visitAt.toLocalDate().toShortDate())
                }
                TextButton(onClick = { showTimeDialog = true }) {
                    Text(stop.visitAt.toTime())
                }
                Text(stop.place.contentType.label)
            }
        },
        trailingContent = {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = onRemoveClick) {
                    Icon(painterResource(R.drawable.ic_close), contentDescription = "삭제")
                }
                Icon(
                    painterResource(R.drawable.ic_drag_handle),
                    contentDescription = "끌어서 순서 변경",
                    modifier = dragHandleModifier.minimumInteractiveComponentSize()
                )
            }
        }
    )
    if (showDateDialog) {
        DateDialog(
            date = stop.visitAt.toLocalDate(),
            minDate = startDate,
            onConfirm = { date ->
                showDateDialog = false
                onVisitAtChange(date.atTime(stop.visitAt.toLocalTime()))
            },
            onDismiss = { showDateDialog = false }
        )
    }
    if (showTimeDialog) {
        TimeDialog(
            time = stop.visitAt.toLocalTime(),
            onConfirm = { time ->
                showTimeDialog = false
                onVisitAtChange(stop.visitAt.toLocalDate().atTime(time))
            },
            onDismiss = { showTimeDialog = false }
        )
    }
}

//minDate를 주면 그보다 앞선 날짜는 고를 수 없다
@Composable
private fun DateDialog(
    date: LocalDate,
    onConfirm: (LocalDate) -> Unit,
    onDismiss: () -> Unit,
    minDate: LocalDate? = null
) {
    val state = rememberDatePickerState(
        initialSelectedDateMillis = date.toUtcMillis(),
        selectableDates = object : SelectableDates {
            override fun isSelectableDate(utcTimeMillis: Long): Boolean =
                minDate == null || utcTimeMillis >= minDate.toUtcMillis()

            override fun isSelectableYear(year: Int): Boolean =
                minDate == null || year >= minDate.year
        }
    )
    DatePickerDialog(
        onDismissRequest = onDismiss,
        confirmButton = {
            TextButton(
                onClick = {
                    state.selectedDateMillis?.let { millis ->
                        onConfirm(Instant.ofEpochMilli(millis).atZone(ZoneOffset.UTC).toLocalDate())
                    }
                }
            ) {
                Text("확인")
            }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("취소") } }
    ) {
        DatePicker(state = state)
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TimeDialog(
    time: LocalTime,
    onConfirm: (LocalTime) -> Unit,
    onDismiss: () -> Unit
) {
    val state = rememberTimePickerState(
        initialHour = time.hour,
        initialMinute = time.minute,
        is24Hour = true
    )
    AlertDialog(
        onDismissRequest = onDismiss,
        confirmButton = {
            TextButton(onClick = {
                onConfirm(
                    LocalTime.of(
                        state.hour,
                        state.minute
                    )
                )
            }) { Text("확인") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("취소") } },
        text = { TimePicker(state = state) }
    )
}

@Preview(showBackground = true)
@Composable
private fun RouteEditPreview() {
    MyApplicationTheme {
        RouteEditContent(
            uiState = RouteEditUiState(title = "부산 1박 2일", startDate = LocalDate.of(2026, 12, 6)),
            onBackClick = {},
            onTitleChange = {},
            onStartDateChange = {},
            onVisitAtChange = { _, _ -> },
            onRemoveStop = {},
            onMoveStop = { _, _ -> },
            onAddPlaceClick = {},
            onSaveClick = {}
        )
    }
}