package com.shp.tripvision.data.remote

import com.shp.tripvision.data.model.Place
import com.shp.tripvision.data.model.PlaceType
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class PlaceSearchDto(
    val total: Int,
    val items: List<PlaceDto>
)

@Serializable
data class PlaceDto(
    @SerialName("content_id") val contentId: String,
    val title: String,
    @SerialName("content_type_id") val contentTypeId: Int,
    val lat: Double,
    val lon: Double,
    val addr: String?,
    val image: String?
)

fun PlaceDto.toPlace(): Place? {
    val type = PlaceType.fromId(contentTypeId) ?: return null

    return Place(
        contentId = contentId,
        title = title,
        contentType = type,
        lat = lat,
        lon = lon,
        addr = addr,
        image = image
    )
}
