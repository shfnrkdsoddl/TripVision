package com.shp.tripvision.di

import com.shp.tripvision.BuildConfig
import com.shp.tripvision.data.remote.PlaceApi
import com.shp.tripvision.data.remote.RouteAssistApi
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import retrofit2.create
import java.util.concurrent.TimeUnit
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {
    @Provides
    @Singleton
    fun provideRetrofit(): Retrofit {
        val json = Json { ignoreUnknownKeys = true }
        //추천은 LLM 호출 후 검증 실패시 최대 3회 반복한다. 1회에 최대 5초가 소모되어 기본 10초로는 시간이 부족함.
        val client = OkHttpClient.Builder()
            .readTimeout(30, TimeUnit.SECONDS)
            .build()
        return Retrofit.Builder()
            .baseUrl(BuildConfig.AI_SERVER_URL)
            .client(client)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()
    }

    @Provides
    @Singleton
    fun providePlaceApi(retrofit: Retrofit): PlaceApi = retrofit.create()


    @Provides
    @Singleton
    fun provideRouteAssistApi(retrofit: Retrofit): RouteAssistApi = retrofit.create()
}