package com.shp.tripvision.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.Query
import androidx.room.Transaction
import androidx.room.Update
import kotlinx.coroutines.flow.Flow

@Dao
interface RouteDao {
    //Transaction: 경로와 장소를 두번의 쿼리로 읽으므로, 그 사이에 저장이 실행되지 않게 묶는다.

    @Transaction
    @Query("SELECT * FROM routes ORDER BY id")
    fun observeRoutes(): Flow<List<RouteWithStops>>

    @Transaction
    @Query("SELECT * FROM routes WHERE id = :id")
    fun observeRoute(id: Long): Flow<RouteWithStops?>

    @Insert
    suspend fun insertRoute(route: RouteEntity): Long

    @Update
    suspend fun updateRoute(route: RouteEntity): Int // 바뀐 줄 수. 0이면 그 id의 경로가 없음.

    @Query("DELETE FROM route_stops WHERE routeId = :routeId")
    suspend fun deleteStops(routeId: Long)

    @Insert
    suspend fun insertStops(stops: List<RouteStopEntity>)

    /*
    * 경로 하나를 통째로 저장한다: 경로를 넣거나 고치고 → 장소를 모두 지우고 → 지금 목록을 다시 넣는다.
    * 한 트랜잭션이라 중간에 실패하면 전부 되돌아간다. 저장된 경로 id를 돌려준다.
    *
    * - route.id == 0: 새 경로. Room이 번호를 매긴다.
    * - 있는 경로: 고친다. 그 id의 경로가 없으면 예외 (없는 경로를 몰래 새로 만들지 않는다).
    * - 장소 id > 0은 그대로 유지하고, 0 이하(편집 중 임시 id)는 0으로 바꿔 Room이 번호를 매기게 한다.
    */

    @Transaction
    suspend fun replaceRoute(route: RouteEntity, stops: List<RouteStopEntity>): Long {
        val routeId = if(route.id==0L) {
            insertRoute(route)
        } else {
            check(updateRoute(route)==1) { "id=${route.id}인 경로가 없다."}
            route.id
        }
        deleteStops(routeId)
        insertStops(stops.map { it.copy(routeId=routeId, id = it.id.coerceAtLeast(0)) })
        return routeId
    }
}