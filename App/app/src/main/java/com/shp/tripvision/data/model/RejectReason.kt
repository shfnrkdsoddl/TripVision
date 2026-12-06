package com.shp.tripvision.data.model

//추천 거절 사유. code는 서버에 보내는 값. 서버의 RejectReason(feedback_store.py)과 같아야 한다
//화면 문구는 UI가 가짐.
enum class RejectReason(val code: String) {
    TOO_FAR("too_far"),
    NOT_SIMILAR("not_similar"),
    NOT_INDOOR("not_indoor"),
    NOT_INTERESTED("not_interested"),
    CLOSED("closed"),
    OTHER("other");

    companion object {
        const val TEXT_MAX = 200
    }
}