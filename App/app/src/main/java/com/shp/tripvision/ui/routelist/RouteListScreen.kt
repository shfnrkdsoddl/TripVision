package com.shp.tripvision.ui.routelist

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.tooling.preview.Preview
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.ui.theme.MyApplicationTheme
import com.shp.tripvision.ui.util.toDay
import com.shp.tripvision.ui.util.toMonthDay

@Composable
fun RouteListScreen(
    onRouteClick: (Long) -> Unit,
    onAddClick: () -> Unit,
    viewModel: RouteListViewModel = viewModel(factory = RouteListViewModel.Factory)
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    RouteListContent(uiState = uiState, onRouteClick = onRouteClick, onAddClick = onAddClick)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun RouteListContent(
    uiState: RouteListUiState,
    onRouteClick: (Long) -> Unit,
    onAddClick: () -> Unit
) {
    Scaffold(
        topBar = { TopAppBar(title = { Text("내 경로") }) },
        floatingActionButton = {
            FloatingActionButton(onClick = onAddClick) { Text("+") }
        }
    ) { innerPadding ->
        when {
            uiState.isLoading -> {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(innerPadding),
                    contentAlignment = Alignment.Center,
                ) {
                    CircularProgressIndicator()
                }
            }

            uiState.routes.isEmpty() -> {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(innerPadding)
                        .padding(32.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Text("아직 만든 경로가 없어요", style = MaterialTheme.typography.titleMedium)
                    Spacer(Modifier.height(8.dp))
                    Text("가고 싶은 부산 장소를 모아 경로를 만들어 보세요", style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(16.dp))
                    Button(onClick = onAddClick) { Text("첫 경로 만들기") }
                }
            }

            else -> LazyColumn(
                modifier = Modifier.padding(innerPadding),
                contentPadding = PaddingValues(
                    start = 16.dp,
                    end = 16.dp,
                    top = 8.dp,
                    bottom = 88.dp
                ),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                items(uiState.routes, key = { it.id }) { route ->
                    RouteCard(route = route, onClick = { onRouteClick(route.id) })
                }
            }
        }


    }
}

@Composable
private fun RouteCard(route: Route, onClick: () -> Unit) {
    Card(onClick = onClick, modifier = Modifier.fillMaxWidth()) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(route.title, style = MaterialTheme.typography.titleMedium)
            Text(
                text = route.summary(),
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
    }
}

private fun Route.summary(): String {
    val end = stops.maxOfOrNull { it.visitAt.toLocalDate() } ?: startDate
    val period = if (end == startDate) {
        startDate.toMonthDay()
    } else {
        "${startDate.toMonthDay()} ~ ${end.toDay()}"
    }
    return "$period · 장소 ${stops.size}곳"
}

@Preview(showBackground = true)
@Composable
private fun RouteListEmptyPreview() {
    MyApplicationTheme {
        RouteListContent(RouteListUiState(isLoading = false), onRouteClick = {}, onAddClick = {})
    }
}