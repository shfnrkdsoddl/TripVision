package com.shp.tripvision.data.remote

import com.shp.tripvision.data.model.Alternative
import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import com.shp.tripvision.data.model.Recommendation
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class RecommendRequestDto(
    val stops: List<StopDto>,
    @SerialName("rain_stop_id") val rainStopId: Long
)

@Serializable
data class RecommendResponseDto(
    @SerialName("recommendation_id") val recommendationId: String,
    val alternatives: List<AlternativeDto>,
    val meta: RecommendMetaDto
)

@Serializable
data class AlternativeDto(
    @SerialName("content_id") val contentId: String,
    val title: String,
    @SerialName("content_type_id") val contentTypeId: Int,
    val lat: Double,
    val lon: Double,
    val addr: String?,
    val image: String?,
    val indoor: String?,
    val km: Double,
    @SerialName("detour_km") val detourKm: Double,
    val reason: String,
)

@Serializable
data class FeedbackRequestDto(
    @SerialName("recommendation_id") val recommendationId: String,
    val action: String,
    @SerialName("content_id") val contentId: String? = null,
    val reasons: List<String>? = null,
    @SerialName("reason_text") val reasonText: String? = null,
)

@Serializable
data class RecommendMetaDto(
    val candidates: Int,
    val attempts: Int,
)

fun RecommendResponseDto.toModel(): Recommendation = Recommendation(
    id = recommendationId,
    alternatives = alternatives.mapNotNull { it.toModel() },
    candidates = meta.candidates,
    attempts = meta.attempts
)

private fun AlternativeDto.toModel(): Alternative? {
    val type = PlaceType.fromId(contentTypeId) ?: return null
    return Alternative(
        place = Place(contentId, title, type, lat, lon, addr, image),
        isIndoor = indoor == "indoor",
        distanceKm = km,
        detourKm = detourKm,
        reason = reason,
    )
}

