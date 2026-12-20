package com.shp.tripvision.data.model

// 서버가 돌려준 대체지 추천. 검증을 통과한 장소만 넘어옴.
data class Recommendation(
    val id: String,
    val alternatives: List<Alternative>,
    val candidates: Int,    //필터링 후 남은 후보 수
    val attempts: Int       //LLM 선택 시도 횟수
)

data class Alternative(
    val place: Place,
    val isIndoor: Boolean, //false면 혼합(일부 실내)
    val distanceKm: Double,
    val detourKm: Double,
    val addedMinutes: Int?,   //바꾸면 늘어나는 실제 이동 시간(분, 줄면 음수). 서버가 구하지 못하면 null
    val reason: String
)
