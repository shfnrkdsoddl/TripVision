package com.shp.tripvision.di

import android.content.Context
import androidx.room.Room
import com.shp.tripvision.data.local.MIGRATION_2_3
import com.shp.tripvision.data.local.MIGRATION_3_4
import com.shp.tripvision.data.local.NotifiedRainDao
import com.shp.tripvision.data.local.RouteDao
import com.shp.tripvision.data.local.SampleRoutesCallback
import com.shp.tripvision.data.local.TripVisionDatabase
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Provider
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object DatabaseModule {

    //DB는 앱 전체에서 하나만 연다.
    @Provides
    @Singleton
    fun provideDatabase(
        @ApplicationContext context: Context,
        routeDao: Provider<RouteDao>
    ): TripVisionDatabase =
        Room.databaseBuilder(context, TripVisionDatabase::class.java, "tripvision.db")
            .addMigrations(MIGRATION_2_3, MIGRATION_3_4)
            .addCallback(SampleRoutesCallback(context, routeDao))
            .build()

    @Provides
    fun provideRouteDao(db: TripVisionDatabase): RouteDao = db.routeDao()

    @Provides
    fun provideNotifiedRainDao(db: TripVisionDatabase): NotifiedRainDao = db.notifiedRainDao()
}