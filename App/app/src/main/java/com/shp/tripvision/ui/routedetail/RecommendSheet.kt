package com.shp.tripvision.ui.routedetail

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.shp.tripvision.data.model.Alternative
import com.shp.tripvision.data.model.RejectReason
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.ui.component.PlaceImage
import com.shp.tripvision.ui.util.toTime
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RecommendSheet(
    state: RecommendState,
    onRetry: (RouteStop) -> Unit,
    onApply: (RouteStop, Alternative) -> Unit,
    onReject: () -> Unit,
    onSubmitReject: (Set<RejectReason>, String?) -> Unit,
    onDismiss: () -> Unit
) {
    if (state == RecommendState.Hidden) return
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
            when (state) {
                is RecommendState.Loading -> LoadingContent(state.target)
                is RecommendState.Loaded ->
                    when {
                        state.result.alternatives.isEmpty() -> FailedContent(
                            state.target,
                            onRetry,
                            onDismiss
                        )

                        state.askingReason -> RejectReasonContent(onSubmitReject)
                        else -> ResultContent(state, onApply, onReject)
                    }

                is RecommendState.Failed -> FailedContent(state.target, onRetry, onDismiss)
                RecommendState.Hidden -> Unit
            }
        }
    }
}

@Composable
private fun ColumnScope.LoadingContent(target: RouteStop) {
    Text("대체지를 찾고 있습니다.", style = MaterialTheme.typography.titleLarge)
    Text(
        "${target.place.title} 대신 갈 만한 실내 장소를 고르고, 실제로 있는 장소인지 확인하고 있습니다.",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    CircularProgressIndicator(
        modifier = Modifier
            .align(Alignment.CenterHorizontally)
            .padding(16.dp)
    )
}

@Composable
private fun ColumnScope.ResultContent(
    state: RecommendState.Loaded,
    onApply: (RouteStop, Alternative) -> Unit,
    onReject: () -> Unit
) {
    val target = state.target
    Text("${target.place.title} 대신 추천된 장소", style = MaterialTheme.typography.titleLarge)
    Text(
        "${target.visitAt.toTime()} 기준 주변 실내 후보 ${state.result.candidates}곳 중에서 추천하는 장소입니다.",
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    state.result.alternatives.forEach { alt ->
        AlternativeCard(alt, onApply = { onApply(target, alt) })
    }
    TextButton(onClick = onReject, modifier = Modifier.align(Alignment.CenterHorizontally)) {
        Text("마음에 드는 곳이 없어요")
    }
}

@Composable
private fun ColumnScope.RejectReasonContent(onSubmit: (Set<RejectReason>, String?) -> Unit) {
    var selected by rememberSaveable { mutableStateOf(setOf<RejectReason>()) }
    var otherText by rememberSaveable { mutableStateOf("") }
    Text("어떤 점이 아쉬웠나요?", style = MaterialTheme.typography.titleLarge)
    Text(
        "여러 개 고를 수 있습니다. 추천을 고치는 데 씁니다.",
        style = MaterialTheme.typography.bodySmall,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        RejectReason.entries.forEach { reason ->
            FilterChip(
                selected = reason in selected,
                onClick = {
                    selected = if (reason in selected) selected - reason else selected + reason
                },
                label = { Text(reason.label) }
            )
        }
    }
    if (RejectReason.OTHER in selected) {
        OutlinedTextField(
            value = otherText,
            onValueChange = { otherText = it.take(RejectReason.TEXT_MAX) },
            label = { Text("기타 사유") },
            supportingText = { Text("${otherText.length} / ${RejectReason.TEXT_MAX}") },
            modifier = Modifier.fillMaxWidth()
        )
    }
    Button(
        onClick = { onSubmit(selected, otherText.takeIf { RejectReason.OTHER in selected }) },
        enabled = selected.isNotEmpty(),
        modifier = Modifier.fillMaxWidth()
    ) { Text("보내기") }
    TextButton(
        onClick = { onSubmit(emptySet(), null) },
        modifier = Modifier.align(Alignment.CenterHorizontally)
    ) { Text("건너뛰기") }
}

@Composable
private fun AlternativeCard(alt: Alternative, onApply: () -> Unit) {
    OutlinedCard(modifier = Modifier.fillMaxWidth()) {
        PlaceImage(
            url = alt.place.image,
            fallbackText = alt.place.title,
            modifier = Modifier
                .fillMaxWidth()
                .height(120.dp)
        )
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(alt.place.title, style = MaterialTheme.typography.titleMedium)
            //판단에 쓰는 숫자, 조건은 태그로, 왜 비슷한지는 본문으로 나눈다
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                InfoTag(
                    text = alt.place.contentType.label,
                    containerColor = MaterialTheme.colorScheme.surfaceVariant,
                    contentColor = MaterialTheme.colorScheme.onSurfaceVariant
                )
                if(alt.isIndoor) {
                    InfoTag(
                        text = "실내",
                        containerColor = MaterialTheme.colorScheme.primaryContainer,
                        contentColor = MaterialTheme.colorScheme.onPrimaryContainer
                    )
                } else {
                    InfoTag(
                        text = "일부 실내",
                        containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                        contentColor = MaterialTheme.colorScheme.onTertiaryContainer
                    )
                }
                InfoTag(
                    text = "${alt.distanceKm.km()}km",
                    containerColor = MaterialTheme.colorScheme.secondaryContainer,
                    contentColor = MaterialTheme.colorScheme.onSecondaryContainer
                )
                InfoTag(
                    text = travelTag(alt),
                    containerColor = MaterialTheme.colorScheme.secondaryContainer,
                    contentColor = MaterialTheme.colorScheme.onSecondaryContainer
                )
            }
            Text(alt.reason, style = MaterialTheme.typography.bodyMedium)
            Button(onClick = onApply, modifier = Modifier.fillMaxWidth()) { Text("이걸로 바꾸기") }
        }
    }
}

//누를 수 없는 정보 표시용 작은 태그. Material 칩은 누르는 부품이라 쓰지 않는다
@Composable
private fun InfoTag(text: String, containerColor: Color, contentColor: Color) {
    Surface(
        color = containerColor,
        contentColor = contentColor,
        shape = MaterialTheme.shapes.small
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.labelMedium,
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
        )
    }
}

@Composable
private fun ColumnScope.FailedContent(
    target: RouteStop,
    onRetry: (RouteStop) -> Unit,
    onDismiss: () -> Unit
) {
    Text(
        "대체지를 찾지 못했습니다",
        style = MaterialTheme.typography.titleLarge,
        modifier = Modifier.align(Alignment.CenterHorizontally),
    )
    Text(
        "근처에 조건에 맞는 실내 장소가 없거나, 서버에 연결하지 못했습니다",
        style = MaterialTheme.typography.bodyMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        textAlign = TextAlign.Center,
        modifier = Modifier.fillMaxWidth(),
    )
    Button(onClick = { onRetry(target) }, modifier = Modifier.fillMaxWidth()) { Text("다시 시도") }
    TextButton(onClick = onDismiss, modifier = Modifier.align(Alignment.CenterHorizontally)) {
        Text("닫기")
    }
}


private fun Double.km(): String = String.format(Locale.US, "%.1f", this)

//바꾸면 이동이 얼마나 달라지는지. 실제 시간을 모르면 직선거리로 (12-20)
internal fun travelTag(alt: Alternative): String {
    val minutes = alt.addedMinutes
    return when {
        minutes == null -> "동선 ${if (alt.detourKm >= 0) "+" else ""}${alt.detourKm.km()}km"
        minutes > 0 -> "이동 +${minutes}분"
        minutes < 0 -> "이동 ${minutes}분"
        else -> "이동 시간 같음"
    }
}

private val RejectReason.label: String
    get() = when (this) {
        RejectReason.TOO_FAR -> "너무 멀어요"
        RejectReason.NOT_SIMILAR -> "원래 가려던 곳과 성격이 달라요"
        RejectReason.NOT_INDOOR -> "비를 피하기 어려워요"
        RejectReason.NOT_INTERESTED -> "이미 가 봤거나 관심 없어요"
        RejectReason.CLOSED -> "문을 닫았거나 시간이 안 맞아요"
        RejectReason.OTHER -> "기타"
    }