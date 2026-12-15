package com.shp.tripvision.ui.routeedit

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.R
import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.rain.needsNotificationPermission
import com.shp.tripvision.ui.component.TripVisionTopBar
import com.shp.tripvision.ui.util.toMonthDay
import com.shp.tripvision.ui.util.toTime
import com.shp.tripvision.ui.util.toUtcMillis
import sh.calvin.reorderable.ReorderableItem
import sh.calvin.reorderable.rememberReorderableLazyListState
import java.time.Instant
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneOffset

@Composable
fun RouteEditScreen(
    onBackClick: () -> Unit,
    onAddPlaceClick: () -> Unit,
    onEndpointClick: (isStart: Boolean) -> Unit,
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
        onAddDay = viewModel::addDay,
        onRemoveDay = viewModel::removeDay,
        onDepartAtChange = viewModel::onDepartAtChange,
        onDeadlineChange = viewModel::onDeadlineChange,
        onRemoveStop = viewModel::removeStop,
        onMoveStop = viewModel::moveStop,
        onEndpointClick = { date, isStart ->
            viewModel.onEndpointClick(date, isStart)
            onEndpointClick(isStart)
        },
        onStayChange = viewModel::setStay,
        onMoveStopToDay = viewModel::moveStopToDay,
        onAddPlaceClick = { date ->
            viewModel.onAddPlaceClick(date)
            onAddPlaceClick()
        },
        onSaveClick = viewModel::save,
    )
}

@Composable
private fun RouteEditContent(
    uiState: RouteEditUiState,
    onBackClick: () -> Unit,
    onTitleChange: (String) -> Unit,
    onStartDateChange: (LocalDate) -> Unit,
    onAddDay: () -> Unit,
    onRemoveDay: (LocalDate) -> Unit,
    onDepartAtChange: (LocalDate, LocalTime) -> Unit,
    onDeadlineChange: (LocalDate, LocalTime?) -> Unit,
    onRemoveStop: (Long) -> Unit,
    onMoveStop: (Long, Long) -> Unit,
    onEndpointClick: (LocalDate, Boolean) -> Unit,
    onStayChange: (Long, Int) -> Unit,
    onMoveStopToDay: (Long, LocalDate) -> Unit,
    onAddPlaceClick: (LocalDate) -> Unit,
    onSaveClick: () -> Unit
) {
    var showStartDateDialog by rememberSaveable { mutableStateOf(false) }
    //지우려는 날. 장소가 있는 날은 한 번 묻는다
    var removingDay by rememberSaveable { mutableStateOf<LocalDate?>(null) }

    //시트를 연 장소
    var editingStopId by rememberSaveable { mutableStateOf<Long?>(null) }

    //비 예보 알림 권한은 경로를 저장할 때 묻는다: 경로가 생겨야 알림이 의미가 있어 "왜 필요한지"가 분명한 순간이다 (12-07 결정)
    //허용하든 거절하든 저장은 그대로 한다. 두 번 거절하면 Android가 더 묻지 않고 바로 거절로 돌려준다
    val context = LocalContext.current
    val permissionLauncher =
        rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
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
                    if (uiState.isSaving) {
                        //구간 계산(서버) + 저장 중
                        CircularProgressIndicator(
                            strokeWidth = 2.dp,
                            modifier = Modifier
                                .padding(horizontal = 16.dp)
                                .size(24.dp)
                        )
                    } else {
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
            verticalArrangement = Arrangement.spacedBy(8.dp),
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
            // 날마다: 제목 → 출발 줄 → 장소들(끌기) → 도착 줄 → 장소 추가. 출발·도착 줄은 끌기 목록 바깥(W1)
            uiState.days.forEachIndexed { index, day ->
                item(key = "header-${day.date}") {
                    DayHeader(
                        dayNumber = index + 1,
                        day = day,
                        canRemove = uiState.days.size > 1,
                        onRemoveClick = {
                            if (day.stops.isEmpty()) onRemoveDay(day.date) else removingDay =
                                day.date
                        }
                    )
                }
                item(key = "start-${day.date}") {
                    EndpointRow(
                        label = "출발",
                        endpoint = day.start,
                        timeText = day.departAt?.let { "출발 ${it.toTime()}" } ?: "출발 시각",
                        dialogTime = day.departAt ?: DEFAULT_DEPART,
                        onTimeChange = { onDepartAtChange(day.date, it) },
                        onClick = { onEndpointClick(day.date, true) },    // 출발 줄
                    )
                }
                items(day.stops, key = { it.id }) { stop ->
                    ReorderableItem(
                        reorderState,
                        key = stop.id,
                        enabled = draggingDate == null || draggingDate == day.date
                    ) { isDragging ->
                        Surface(shadowElevation = if (isDragging) 4.dp else 0.dp) {
                            Column {
                                StopEditItem(
                                    stop = stop,
                                    showArrival = !day.needsCalc,
                                    onRemoveClick = { onRemoveStop(stop.id) },
                                    dragHandleModifier = Modifier.draggableHandle(
                                        onDragStarted = { draggingDate = day.date },
                                        onDragStopped = { draggingDate = null },
                                        ),
                                    onClick = { editingStopId = stop.id },
                                    )
                                HorizontalDivider()
                            }
                        }
                    }
                }
                item(key = "end-${day.date}") {
                    EndpointRow(
                        label = "도착",
                        endpoint = day.end,
                        timeText = day.deadline?.let { "마감 ${it.toTime()}" } ?: "마감 없음",
                        dialogTime = day.deadline ?: LocalTime.of(18, 0),
                        onTimeChange = { onDeadlineChange(day.date, it) },
                        onTimeClear = { onDeadlineChange(day.date, null) },
                        onClick = { onEndpointClick(day.date, false) },   // 도착 줄
                    )
                }
                item(key = "add-${day.date}") {
                    OutlinedButton(
                        onClick = { onAddPlaceClick(day.date) },
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Text("+ ${index + 1}일차에 장소 추가")
                    }
                }
            }
            item(key = "addDay") {
                OutlinedButton(onClick = onAddDay, modifier = Modifier.fillMaxWidth()) {
                    Text("+ 하루 추가")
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
    removingDay?.let { date ->
        val dayNumber = uiState.days.indexOfFirst { it.date == date } + 1
        AlertDialog(
            onDismissRequest = { removingDay = null },
            confirmButton = {
                TextButton(onClick = {
                    onRemoveDay(date)
                    removingDay = null
                }) { Text("지우기") }
            },
            dismissButton = { TextButton(onClick = { removingDay = null }) { Text("취소") } },
            text = { Text("${dayNumber}일차와 그날 장소를 모두 지웁니다. 뒤의 날은 하루씩 당겨집니다.") }
        )
    }
    editingStopId?.let { id ->
        val day = uiState.days.firstOrNull { d -> d.stops.any { it.id == id } }
        val stop = day?.stops?.first { it.id == id }
        if (day != null && stop != null) {
            StopSheet(
                stop = stop,
                otherDays = uiState.days.mapIndexedNotNull { i, d -> (i + 1 to d.date).takeIf { d.date != day.date } },
                onStayChange = { onStayChange(id, it) },
                onMoveToDay = { onMoveStopToDay(id, it) },
                onDismiss = { editingStopId = null },
            )
        }
    }
}

@Composable
private fun StopEditItem(
    stop: RouteStop,
    showArrival: Boolean,
    onClick: () -> Unit,
    onRemoveClick: () -> Unit,
    dragHandleModifier: Modifier,
) {
    ListItem(
        modifier = Modifier.clickable(onClick = onClick),
        headlineContent = { Text(stop.place.title) },
        supportingContent = {
            //도착 시각은 계산을 마친 날만 보여 준다(계산 전 visitAt은 의미가 없다)
            val stay = "${stayText(stop.stayMinutes)} 머묾"
            Text(if (showArrival) "도착 ${stop.visitAt.toTime()} · $stay" else "$stay · ${stop.place.contentType.label}")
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
    onDismiss: () -> Unit,
    onClear: (() -> Unit)? = null,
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
        dismissButton = {
            Row {
                if (onClear != null) TextButton(onClick = onClear) { Text("지우기") }
                TextButton(onClick = onDismiss) { Text("취소") }
            }
        },
        text = { TimePicker(state = state) }
    )
}

@Composable
private fun DayHeader(
    dayNumber: Int,
    day: RouteDay,
    canRemove: Boolean,
    onRemoveClick: () -> Unit
) {
    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
        Text(
            "${dayNumber}일차 · ${day.date.toMonthDay()}",
            style = MaterialTheme.typography.titleMedium,
            modifier = Modifier.weight(1f)
        )
        if (day.needsCalc) {
            Text(
                "시각 계산 필요",
                style = MaterialTheme.typography.labelMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
        if (canRemove) {
            IconButton(onClick = onRemoveClick) {
                Icon(
                    painterResource(R.drawable.ic_close),
                    contentDescription = "${dayNumber}일차 지우기"
                )
            }
        }
    }
}

//하루의 출발·도착 줄 (W1). 출발지·도착지 고르기는 6-3에서 붙인다
@Composable
private fun EndpointRow(
    label: String,
    endpoint: Endpoint?,
    timeText: String,
    dialogTime: LocalTime,
    onClick: () -> Unit,
    onTimeChange: (LocalTime) -> Unit,
    onTimeClear: (() -> Unit)? = null,
) {
    var showTimeDialog by rememberSaveable { mutableStateOf(false) }
    ListItem(
        modifier = Modifier.clickable(onClick = onClick),
        overlineContent = { Text(label) },
        headlineContent = { Text(endpoint?.name ?: "${label}지를 정해 주세요") },
        supportingContent = endpoint?.category?.let { category -> { Text(category) } },
        trailingContent = {
            TextButton(onClick = { showTimeDialog = true }) { Text(timeText) }
        }
    )
    if (showTimeDialog) {
        TimeDialog(
            time = dialogTime,
            onConfirm = {
                showTimeDialog = false
                onTimeChange(it)
            },
            onDismiss = { showTimeDialog = false },
            onClear = onTimeClear?.let { clear ->
                {
                    showTimeDialog = false
                    clear()
                }
            }
        )
    }
}