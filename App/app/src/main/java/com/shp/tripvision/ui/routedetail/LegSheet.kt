package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.shp.tripvision.data.model.TravelMode
import com.shp.tripvision.schedule.legMinutes

//수단 칸: 자동(null) / 도보 / 대중교통 (12-16 결정)
private val MODE_OPTIONS = listOf(null to "자동", TravelMode.WALK to "도보", TravelMode.TRANSIT to "대중교통")

//구간 줄을 누르면 여는 시트 (12-13 결정 9, V2): 요약, 노선 단계, 수단 바꾸기, 길찾기
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LegSheet(
    row: LegRow,
    changing: Boolean,
    onModeChange: (TravelMode?) -> Unit,
    onDirectionsClick: () -> Unit,
    onDismiss: () -> Unit,
) {
    val leg = row.leg
    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(start = 24.dp, end = 24.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text("${row.from.name} → ${row.to.name}", style = MaterialTheme.typography.titleMedium)
            Text(legSummary(leg), style = MaterialTheme.typography.titleLarge)
            legStatusNote(leg)?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
            }

            val transit = leg.transit
            if (leg.mode == TravelMode.TRANSIT && transit != null) {
                Column {
                    transit.steps.forEach { step ->
                        ListItem(
                            headlineContent = { Text(stepTitle(step)) },
                            supportingContent = { Text(stepDetail(step)) }
                        )
                    }
                }
                Text(
                    "정류장까지 걷는 시간 포함, 기다리는 시간 제외 · 도보로 가면 ${legMinutes(leg.walkMinutes)}분 · ${distanceText(leg.walkMeters)}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            HorizontalDivider()
            Text("이동 수단", style = MaterialTheme.typography.titleSmall)
            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                MODE_OPTIONS.forEachIndexed { index, (mode, label) ->
                    SegmentedButton(
                        selected = leg.requestedMode == mode,
                        onClick = { onModeChange(mode) },
                        enabled = !changing,
                        shape = SegmentedButtonDefaults.itemShape(index, MODE_OPTIONS.size),
                        label = { Text(label) }
                    )
                }
            }
            if (changing) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Text(
                "자동: 걸어서 15분 이하면 도보, 넘으면 대중교통",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
            OutlinedButton(onClick = onDirectionsClick, modifier = Modifier.fillMaxWidth()) {
                Text("네이버 지도로 길찾기")
            }
        }
    }
}