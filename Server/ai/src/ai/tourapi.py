"""한국관광공사 TourAPI(국문 관광정보 서비스, KorService2) 클라이언트."""
from typing import Any

import httpx

BASE_URL = "https://apis.data.go.kr/B551011/KorService2"

# 법정동 시도 코드. KorService2에서는 예전 areaCode 대신 이 값으로 지역을 거른다.
# (areaCode=6으로 조회하면 부산 데이터의 약 5%만 나온다. docs/troubleshooting.md TS-01)
BUSAN_LDONG_REGN_CD = 26


class TourApiError(Exception):
    """TourAPI가 HTTP 200이어도 resultCode로 실패를 알릴 때 쓴다."""


def _as_list(items: Any) -> list[dict]:
    # 결과가 없으면 items가 빈 문자열로 오고, 1건이면 dict 하나로 올 수 있다.
    if not items:
        return []
    item = items.get("item", [])
    return item if isinstance(item, list) else [item]


class TourApiClient:
    def __init__(self, service_key: str, client: httpx.Client | None = None) -> None:
        if not service_key:
            raise ValueError("TOUR_API_KEY가 비어 있다. Server/ai/.env를 확인한다.")
        self._key = service_key
        self._client = client or httpx.Client(timeout=15)

    def _get(self, operation: str, **params: Any) -> dict:
        query = {
            "serviceKey": self._key,
            "MobileOS": "ETC",
            "MobileApp": "TripVision",
            "_type": "json",
            **params,
        }
        last_error: Exception | None = None
        for _ in range(3):  # 일시적인 네트워크 오류는 두 번까지 다시 시도한다.
            try:
                resp = self._client.get(f"{BASE_URL}/{operation}", params=query)
                resp.raise_for_status()
                data = resp.json()
                break
            except (httpx.HTTPError, ValueError) as e:
                last_error = e
        else:
            # 오류 메시지의 URL에 키가 들어 있으므로 키를 가린다.
            raise TourApiError(f"{operation} 요청 실패: {str(last_error).replace(self._key, '<KEY>')}")

        header = data.get("response", {}).get("header", {})
        if header.get("resultCode") != "0000":
            raise TourApiError(f"{operation}: {header.get('resultCode')} {header.get('resultMsg')}")
        return data["response"]["body"]

    def area_based_list(self, l_dong_regn_cd: int, content_type_id: int) -> tuple[list[dict], int]:
        """지역·타입 조건의 목록을 모든 페이지에 걸쳐 받는다. (항목 목록, totalCount)를 돌려준다."""
        rows, page, total = [], 1, 0
        while True:
            body = self._get(
                "areaBasedList2",
                lDongRegnCd=l_dong_regn_cd,
                contentTypeId=content_type_id,
                numOfRows=1000,
                pageNo=page,
                arrange="A",  # 제목순: 페이지를 나눠 받아도 순서가 바뀌지 않게
            )
            total = int(body.get("totalCount", 0))
            rows.extend(_as_list(body.get("items")))
            if len(rows) >= total or not body.get("items"):
                return rows, total
            page += 1

    def detail_common(self, content_id: str) -> dict:
        """장소 하나의 공통 정보(설명글 overview 포함)를 받는다."""
        items = _as_list(self._get("detailCommon2", contentId=content_id).get("items"))
        if not items:
            raise TourApiError(f"detailCommon2: contentId={content_id} 결과 없음")
        return items[0]
