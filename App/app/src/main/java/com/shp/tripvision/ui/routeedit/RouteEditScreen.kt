package com.shp.tripvision.ui.routeedit

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DatePicker
import androidx.compose.material3.DatePickerDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ListItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TimePicker
import androidx.compose.material3.rememberDatePickerState
import androidx.compose.material3.rememberTimePickerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.ui.component.TripVisionTopBar
import com.shp.tripvision.ui.theme.MyApplicationTheme
import com.shp.tripvision.ui.util.toMonthDay
import com.shp.tripvision.ui.util.toShortDate
import com.shp.tripvision.ui.util.toTime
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
        onAddPlaceClick = onAddPlaceClick,
        onSaveClick = viewModel::save
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RouteEditContent(
    uiState: RouteEditUiState,
    onBackClick: () -> Unit,
    onTitleChange: (String) -> Unit,
    onStartDateChange: (LocalDate) -> Unit,
    onVisitAtChange: (Long, LocalDateTime) -> Unit,
    onAddPlaceClick: () -> Unit,
    onSaveClick: () -> Unit
) {
    var showStartDateDialog by rememberSaveable { mutableStateOf(false) }

    Scaffold(
        topBar = {
            TripVisionTopBar(
                title = if (uiState.isNew) "경로 만들기" else "경로 편집",
                onBackClick = onBackClick,
                actions = {
                    TextButton(onClick = onSaveClick, enabled = uiState.canSave) { Text("저장") }
                }
            )
        }
    ) { innerPadding ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item {
                OutlinedTextField(
                    value = uiState.title,
                    onValueChange = onTitleChange,
                    label = { Text("경로 이름") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
            }
            item {
                OutlinedButton(
                    onClick = { showStartDateDialog = true },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("시작일 ${uiState.startDate.toMonthDay()}")
                }
            }
            items(uiState.stops, key = { it.id }) { stop ->
                StopEditItem(
                    stop = stop,
                    onVisitAtChange = { onVisitAtChange(stop.id, it) }
                )
                HorizontalDivider()
            }
            item {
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
private fun StopEditItem(stop: RouteStop, onVisitAtChange: (LocalDateTime) -> Unit) {
    var showDateDialog by rememberSaveable { mutableStateOf(false) }
    var showTimeDialog by rememberSaveable { mutableStateOf(false) }

    ListItem(
        headlineContent = { Text(stop.place.title) },
        supportingContent = { Text(stop.place.contentType.label) },
        trailingContent = {
            Row {
                TextButton(onClick = { showDateDialog = true }) {
                    Text(stop.visitAt.toLocalDate().toShortDate())
                }
                TextButton(onClick = { showTimeDialog = true }) {
                    Text(stop.visitAt.toTime())
                }
            }
        }
    )
    if (showDateDialog) {
        DateDialog(
            date = stop.visitAt.toLocalDate(),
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

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DateDialog(
    date: LocalDate,
    onConfirm: (LocalDate) -> Unit,
    onDismiss: () -> Unit
) {
    val state = rememberDatePickerState(
        initialSelectedDateMillis = date.atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli()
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
            onAddPlaceClick = {},
            onSaveClick = {}
        )
    }
}