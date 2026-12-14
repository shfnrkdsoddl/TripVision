package com.shp.tripvision.data.local

import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

/*
 * version 2 → 3 (12-14): 시각 자동 계산 구조 (docs/devlog.md 12-13 결정 5-①·5-⑤, 12-14 T-B)
 * - route_stops에 머무는 시간(stayMinutes, 기본 60분)
 * - route_days(하루 출발·도착), route_legs(구간) 새로 만들기. SQL은 schemas/…/3.json의 createSql 그대로
 * - 기존 경로: 방문 시각은 그대로 두고, 장소의 날짜마다(+ 경로 시작 날짜) route_days 행을 만든다.
 *   출발지·도착지는 비우고 needsCalc = 1 ("시각 계산 필요"). 구간은 다음 저장 때 계산한다.
 * 자동 마이그레이션은 이런 데이터 옮기기를 못 해서 직접 쓴다.
 */
val MIGRATION_2_3 = object: Migration(2,3) {
    override fun migrate(db: SupportSQLiteDatabase) {
        db.execSQL("ALTER TABLE `route_stops` ADD COLUMN `stayMinutes` INTEGER NOT NULL DEFAULT 60")

        db.execSQL(
            "CREATE TABLE IF NOT EXISTS `route_days` (`routeId` INTEGER NOT NULL, `date` TEXT NOT NULL, " +
                    "`departAt` TEXT, `deadline` TEXT, `needsCalc` INTEGER NOT NULL, " +
                    "`start_id` TEXT, `start_name` TEXT, `start_kind` TEXT, `start_lat` REAL, `start_lon` REAL, " +
                    "`end_id` TEXT, `end_name` TEXT, `end_kind` TEXT, `end_lat` REAL, `end_lon` REAL, " +
                    "PRIMARY KEY(`routeId`, `date`), " +
                    "FOREIGN KEY(`routeId`) REFERENCES `routes`(`id`) ON UPDATE NO ACTION ON DELETE CASCADE )"
        )
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS `route_legs` (`routeId` INTEGER NOT NULL, `date` TEXT NOT NULL, " +
                    "`legOrder` INTEGER NOT NULL, `fromKey` TEXT NOT NULL, `toKey` TEXT NOT NULL, " +
                    "`mode` TEXT NOT NULL, `requestedMode` TEXT, `minutes` REAL NOT NULL, `meters` INTEGER NOT NULL, " +
                    "`walkMinutes` REAL NOT NULL, `walkMeters` INTEGER NOT NULL, `transitStatus` TEXT NOT NULL, " +
                    "`fetchedAt` TEXT NOT NULL, `transitStale` INTEGER NOT NULL, `path` TEXT NOT NULL, `transit` TEXT, " +
                    "PRIMARY KEY(`routeId`, `date`, `legOrder`), " +
                    "FOREIGN KEY(`routeId`) REFERENCES `routes`(`id`) ON UPDATE NO ACTION ON DELETE CASCADE )"
        )

        // 장소가 있는 날짜마다 하루 행 (visitAt은 "yyyy-MM-ddTHH:mm:ss" 문자열이라 앞 10글자가 날짜)
        db.execSQL(
            "INSERT INTO `route_days` (`routeId`, `date`, `needsCalc`) " +
                    "SELECT DISTINCT `routeId`, substr(`visitAt`, 1, 10), 1 FROM `route_stops`"
        )
        // 장소가 아직 없는 경로도 시작 날짜의 하루는 있게 (이미 있으면 건너뜀)
        db.execSQL(
            "INSERT OR IGNORE INTO `route_days` (`routeId`, `date`, `needsCalc`) " +
                    "SELECT `id`, `startDate`, 1 FROM `routes`"
        )
    }
}