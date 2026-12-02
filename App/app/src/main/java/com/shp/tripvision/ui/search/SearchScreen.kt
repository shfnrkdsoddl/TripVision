package com.shp.tripvision.ui.search

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ListItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.hilt.lifecycle.viewmodel.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.ui.component.TripVisionTopBar

private val typeFilters = listOf(
    null,
    PlaceType.ATTRACTION,
    PlaceType.CULTURE,
    PlaceType.SHOPPING,
    PlaceType.RESTAURANT
)

@Composable
fun SearchScreen(
    onBackClick: (() -> Unit)? = null,
    onAddClick: ((Place) -> Unit)? = null,
    viewModel: SearchViewModel = hiltViewModel()
) {
    val query by viewModel.query.collectAsStateWithLifecycle()
    val type by viewModel.type.collectAsStateWithLifecycle()
    val result by viewModel.result.collectAsStateWithLifecycle()

    SearchContent(
        query = query,
        selectedType = type,
        result = result,
        onQueryChange = viewModel::onQueryChange,
        onTypeChange = viewModel::onTypeChange,
        onRetryClick = viewModel::retry,
        onBackClick = onBackClick,
        onAddClick = onAddClick
    )

}

@Composable
private fun SearchContent(
    query: String,
    selectedType: PlaceType?,
    result: SearchResultState,
    onQueryChange: (String) -> Unit,
    onTypeChange: (PlaceType?) -> Unit,
    onRetryClick: () -> Unit,
    onBackClick: (() -> Unit)?,
    onAddClick: ((Place) -> Unit)?
) {
    Scaffold(topBar = {
        TripVisionTopBar(
            title = "장소 검색",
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
                onValueChange = onQueryChange,
                placeholder = { Text("검색어 입력 (예: 박물관)") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
            )
            LazyRow(
                contentPadding = PaddingValues(horizontal = 16.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                items(typeFilters) { type ->
                    FilterChip(
                        selected = type == selectedType,
                        onClick = { onTypeChange(type) },
                        label = { Text(type?.label ?: "전체") }
                    )
                }
            }
            when (result) {
                SearchResultState.Loading -> CenterColumn { CircularProgressIndicator() }

                SearchResultState.Error -> CenterColumn {
                    Text("서버에 연결하지 못했습니다.")
                    Button(onClick = onRetryClick) { Text("다시 시도") }
                }

                is SearchResultState.Success ->
                    if (result.places.isEmpty()) {
                        CenterColumn { Text("검색 결과가 없습니다.") }
                    } else {
                        PlaceList(
                            total = result.total,
                            places = result.places,
                            onAddClick = onAddClick
                        )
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

@Composable
private fun PlaceList(total: Int, places: List<Place>, onAddClick: ((Place) -> Unit)?) {
    LazyColumn {
        item {
            Text(
                text = if (total > places.size) "총 ${total}곳 중 ${places.size}곳"
                else "총 ${total}곳",
                style = MaterialTheme.typography.labelMedium,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
            )
        }
        items(places, key = { it.contentId }) { place ->
            ListItem(
                headlineContent = { Text(place.title) },
                supportingContent = { Text(place.summary()) },
                trailingContent = onAddClick?.let { add ->
                    { TextButton(onClick = { add(place) }) { Text("추가") } }
                }
            )
            HorizontalDivider()
        }
    }
}


private fun Place.summary(): String {
    val district = addr?.split(" ")?.getOrNull(1)
    return listOfNotNull(contentType.label, district).joinToString(" · ")
}
