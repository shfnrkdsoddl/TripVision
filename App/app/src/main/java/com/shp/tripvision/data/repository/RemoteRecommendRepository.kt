package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Alternative
import com.shp.tripvision.data.model.Recommendation
import com.shp.tripvision.data.model.RejectReason
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop
import com.shp.tripvision.data.remote.FeedbackRequestDto
import com.shp.tripvision.data.remote.RecommendRequestDto
import com.shp.tripvision.data.remote.RouteAssistApi
import com.shp.tripvision.data.remote.toDto
import com.shp.tripvision.data.remote.toModel
import javax.inject.Inject

class RemoteRecommendRepository @Inject constructor(
    private val api: RouteAssistApi
) : RecommendRepository {
    override suspend fun recommend(day: RouteDay, target: RouteStop): Recommendation =
        api.recommend(
            RecommendRequestDto(day.stops.map { it.toDto() }, target.id, day.start?.id, day.end?.id)
        ).toModel()

    override suspend fun accept(
        recommendation: Recommendation,
        alternative: Alternative
    ) = api.sendFeedback(
        FeedbackRequestDto(
            recommendation.id,
            "accept",
            alternative.place.contentId
        )
    )

    override suspend fun reject(
        recommendation: Recommendation,
        reasons: Set<RejectReason>,
        reasonText: String?
    ) =
        api.sendFeedback(FeedbackRequestDto(
            recommendationId = recommendation.id,
            action = "reject",
            reasons = reasons.map { it.code }.ifEmpty { null },
            reasonText = reasonText?.trim()?.ifEmpty { null },
        ))
}