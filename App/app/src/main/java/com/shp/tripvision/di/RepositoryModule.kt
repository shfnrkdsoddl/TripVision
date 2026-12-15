package com.shp.tripvision.di

import com.shp.tripvision.data.repository.DataStoreSettingsRepository
import com.shp.tripvision.data.repository.PlaceRepository
import com.shp.tripvision.data.repository.RainAlertLog
import com.shp.tripvision.data.repository.RecommendRepository
import com.shp.tripvision.data.repository.RemotePlaceRepository
import com.shp.tripvision.data.repository.RemoteRecommendRepository
import com.shp.tripvision.data.repository.RemoteRoutingRepository
import com.shp.tripvision.data.repository.RemoteWeatherRepository
import com.shp.tripvision.data.repository.RoomRainAlertLog
import com.shp.tripvision.data.repository.RoomRouteRepository
import com.shp.tripvision.data.repository.RouteRepository
import com.shp.tripvision.data.repository.RoutingRepository
import com.shp.tripvision.data.repository.SettingsRepository
import com.shp.tripvision.data.repository.WeatherRepository
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
abstract class RepositoryModule {
    @Binds
    @Singleton
    abstract fun bindRouteRepository(impl: RoomRouteRepository): RouteRepository

    @Binds
    @Singleton
    abstract fun bindPlaceRepository(impl: RemotePlaceRepository): PlaceRepository

    @Binds
    @Singleton
    abstract fun bindWeatherRepository(impl: RemoteWeatherRepository): WeatherRepository

    @Binds
    @Singleton
    abstract fun bindRecommendRepository(impl: RemoteRecommendRepository): RecommendRepository

    @Binds
    @Singleton
    abstract fun bindRainAlertLog(impl: RoomRainAlertLog): RainAlertLog

    @Binds
    @Singleton
    abstract fun bindSettingsRepository(impl: DataStoreSettingsRepository): SettingsRepository

    @Binds
    @Singleton
    abstract fun bindRoutingRepository(impl: RemoteRoutingRepository): RoutingRepository
}