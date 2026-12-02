package com.shp.tripvision.ui.routeedit

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.shp.tripvision.data.model.Route
import com.shp.tripvision.data.repository.RouteRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate
import javax.inject.Inject

data class RouteEditUiState(
    val title: String = "",
    val startDate: LocalDate = LocalDate.now(),
    val isSaving: Boolean = false,
    val savedRouteId: Long? = null
) {
    val canSave: Boolean get() = title.isNotBlank() && !isSaving
}

@HiltViewModel
class RouteEditViewModel @Inject constructor(
    private val repository: RouteRepository
) : ViewModel() {
    private val _uiState = MutableStateFlow(RouteEditUiState())
    val uiState: StateFlow<RouteEditUiState> = _uiState.asStateFlow()

    fun onTitleChange(title: String) = _uiState.update { it.copy(title = title) }

    fun onStartDateChange(date: LocalDate) = _uiState.update { it.copy(startDate = date) }

    fun save() {
        val state = _uiState.value
        if(!state.canSave) return
        _uiState.update { it.copy(isSaving = true) }
        viewModelScope.launch {
            val id = repository.saveRoute(
                Route(
                    id = 0,
                    title = state.title.trim(),
                    startDate = state.startDate,
                    stops = emptyList()
                )
            )
            _uiState.update { it.copy(savedRouteId = id) }
        }
    }
}