package com.shp.tripvision.di

import com.shp.tripvision.data.repository.PlaceRepository
import com.shp.tripvision.data.repository.RemotePlaceRepository
import com.shp.tripvision.data.repository.RoomRouteRepository
import com.shp.tripvision.data.repository.RouteRepository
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
}