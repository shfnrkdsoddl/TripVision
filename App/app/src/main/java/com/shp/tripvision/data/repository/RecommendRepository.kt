package com.shp.tripvision.data.repository

import com.shp.tripvision.data.model.Alternative
import com.shp.tripvision.data.model.Recommendation
import com.shp.tripvision.data.model.RejectReason
import com.shp.tripvision.data.model.RouteDay
import com.shp.tripvision.data.model.RouteStop

interface RecommendRepository {
    //그날(장소, 출발지, 도착지) 중 target을 대체할 장소. 서버가 LangGraph로 선택 및 검증한다.
    suspend fun recommend(day: RouteDay, target: RouteStop): Recommendation

    suspend fun accept(recommendation: Recommendation, alternative: Alternative)

    //reasons가 비어있으면 사유 응답을 안한 거절.
    //reasonText는 OTHER을 선택했을 때 한정
    suspend fun reject(recommendation: Recommendation, reasons: Set<RejectReason>, reasonText: String?)
}