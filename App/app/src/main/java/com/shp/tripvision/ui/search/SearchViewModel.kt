package com.shp.tripvision.ui.search

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.repository.PlaceRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flatMapLatest
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.update
import retrofit2.HttpException
import java.io.IOException
import javax.inject.Inject

sealed interface SearchResultState {
    data object Loading : SearchResultState
    data object Error : SearchResultState
    data class Success(val total: Int, val places: List<Place>) : SearchResultState
}

@OptIn(FlowPreview::class, ExperimentalCoroutinesApi::class)
@HiltViewModel
class SearchViewModel @Inject constructor(
    private val repository: PlaceRepository
) : ViewModel() {
    private val _query = MutableStateFlow("")
    val query: StateFlow<String> = _query.asStateFlow()

    private val _type = MutableStateFlow<PlaceType?>(null)
    val type: StateFlow<PlaceType?> = _type.asStateFlow()

    private val retryCount = MutableStateFlow(0)

    val result: StateFlow<SearchResultState> =
        combine(
            _query.debounce(300).map { it.trim() }.distinctUntilChanged(),
            _type,
            retryCount
        ) { query, type, _ -> query to type }
            .flatMapLatest { (query, type) ->
                flow {
                    emit(SearchResultState.Loading)
                    emit(search(query, type))
                }
            }
            .stateIn(
                scope = viewModelScope,
                started = SharingStarted.WhileSubscribed(5_000),
                initialValue = SearchResultState.Loading
            )

    fun onQueryChange(query: String) {
        _query.value = query
    }

    fun onTypeChange(type: PlaceType?) {
        _type.value = type
    }

    fun retry() = retryCount.update { it + 1 }

    private suspend fun search(query: String, type: PlaceType?): SearchResultState =
        try {
            val found = repository.searchPlaces(query, type)
            SearchResultState.Success(total = found.total, places = found.places)
        } catch (e: IOException) {
            SearchResultState.Error
        } catch (e: HttpException) {
            SearchResultState.Error
        }
}