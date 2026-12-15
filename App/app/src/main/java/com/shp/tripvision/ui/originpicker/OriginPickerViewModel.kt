package com.shp.tripvision.ui.originpicker

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shp.tripvision.data.model.Endpoint
import com.shp.tripvision.data.repository.RoutingRepository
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

sealed interface OriginResultState {
    data object Loading : OriginResultState
    data object Error : OriginResultState
    data class Success(val endpoints: List<Endpoint>) : OriginResultState
}

//하루의 출발지·도착지 검색 (서버 /origins). 빈 검색어면 교통 거점 8곳, 아니면 거점이 먼저, 그다음 숙소
@OptIn(FlowPreview::class, ExperimentalCoroutinesApi::class)
@HiltViewModel
class OriginPickerViewModel @Inject constructor(
    private val repository: RoutingRepository
) : ViewModel() {
    private val _query = MutableStateFlow("")
    val query: StateFlow<String> = _query.asStateFlow()

    private val retryCount = MutableStateFlow(0)

    val result: StateFlow<OriginResultState> =
        combine(
            _query.debounce(300).map { it.trim() }.distinctUntilChanged(),
            retryCount
        ) { query, _ -> query }
            .flatMapLatest { query ->
                flow {
                    emit(OriginResultState.Loading)
                    emit(search(query))
                }
            }
            .stateIn(
                scope = viewModelScope,
                started = SharingStarted.WhileSubscribed(5_000),
                initialValue = OriginResultState.Loading
            )

    fun onQueryChange(query: String) {
        _query.value = query
    }

    fun retry() = retryCount.update { it + 1 }

    private suspend fun search(query: String): OriginResultState =
        try {
            OriginResultState.Success(repository.searchOrigins(query))
        } catch (e: IOException) {
            OriginResultState.Error
        } catch (e: HttpException) {
            OriginResultState.Error
        }
}