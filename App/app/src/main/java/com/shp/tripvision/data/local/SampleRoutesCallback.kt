package com.shp.tripvision.data.local

import android.content.Context
import androidx.room.RoomDatabase
import androidx.sqlite.db.SupportSQLiteDatabase
import com.shp.tripvision.data.repository.SampleRoutes
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import javax.inject.Provider

//DB 파일이 처음 생성될때 한번만 예시 경로를 넣는다. 사용자가 삭제시 다시 생기지 않음.
//onCreate 안에서 DAO를 부르면 아직 열리는 중인 DB를 다시 열려고 해서 멈출 수 있다.
//코루틴으로 넘겨 DB가 열린 뒤에 넣는다. 목록 화면은 Flow라 넣는 즉시 갱신된다.
//DAO는 Provider로 받는다. DB를 만드는 중에 DAO(=DB)를 요구하면 순환 의존이 되기 때문이다.
class SampleRoutesCallback(
    private val context: Context,
    private val routeDao: Provider<RouteDao>
) : RoomDatabase.Callback() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onCreate(db: SupportSQLiteDatabase) {
        scope.launch {
            val dao = routeDao.get()
            val json = context.assets.open("sample_legs.json").bufferedReader().use { it.readText() }
            SampleRoutes.withLegs(json).forEach { route ->
                // 새 번호를 받게 경로·장소 id를 0으로
                val newRoute = route.copy(
                    id = 0,
                    days = route.days.map { day -> day.copy(stops = day.stops.map { it.copy(id = 0) }) },
                )
                val rows = newRoute.toRows()
                dao.replaceRoute(rows.route, rows.days, rows.stops, rows.legs)
            }
        }
    }
}