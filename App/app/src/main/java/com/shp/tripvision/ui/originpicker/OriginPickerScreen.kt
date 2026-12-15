package com.shp.tripvision.ui.originpicker

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.ui.component.TripVisionTopBar

@Composable
fun OriginPickerScreen(
    isStart: Boolean,
    onBackClick: () -> Unit,
    onPick: (Endpoint) -> Unit,
    viewModel: OriginPickerViewModel = hiltViewModel()
) {
    val query by viewModel.query.collectAsStateWithLifecycle()
    val result by viewModel.result.collectAsStateWithLifecycle()

    Scaffold(topBar = {
        TripVisionTopBar(
            title = if (isStart) "출발지 고르기" else "도착지 고르기",
            onBackClick = onBackClick
        )
    }) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            OutlinedTextField(
                value = query,
                onValueChange = viewModel::onQueryChange,
                placeholder = { Text("숙소, 역 이름 (예: 부산역)") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
            )
            when (val state = result) {
                OriginResultState.Loading -> CenterColumn { CircularProgressIndicator() }
                OriginResultState.Error -> CenterColumn {
                    Text("서버에 연결하지 못했습니다.")
                    Button(onClick = viewModel::retry) { Text("다시 시도") }
                }
                is OriginResultState.Success ->
                    if(state.endpoints.isEmpty()) {
                        CenterColumn { Text("찾는 숙소, 역이 없습니다.") }
                    } else {
                        LazyColumn {
                            if(query.isBlank()) {
                                item {
                                    Text(
                                        "역, 터미널, 공항 (숙소는 이름으로 찾으세요)",
                                        style = MaterialTheme.typography.labelMedium,
                                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
                                    )
                                }
                            }
                            items(state.endpoints, key = {it.id}) {endpoint ->
                                ListItem(
                                    headlineContent = { Text(endpoint.name) },
                                    supportingContent = {
                                        Text(listOfNotNull(endpoint.category, endpoint.addr).joinToString(" · "))
                                    },
                                    modifier = Modifier.clickable { onPick(endpoint) }
                                )
                                HorizontalDivider()
                            }
                        }
                    }
            }
        }
    }
}


@Composable
private fun CenterColumn(content: @Composable () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize(),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) { content() }
}