package com.shp.tripvision.di

import com.shp.tripvision.BuildConfig
import com.shp.tripvision.data.remote.PlaceApi
import com.shp.tripvision.data.remote.RouteAssistApi
import com.shp.tripvision.data.remote.RoutingApi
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
            // 모든 요청에 앱 키 헤더를 붙인다. 화면·API 인터페이스마다 넣지 않고 한 곳에서 처리한다
            .addInterceptor { chain ->
                val request = chain.request().newBuilder()
                    .header("X-App-Key", BuildConfig.APP_API_KEY)
                    .build()
                chain.proceed(request)
            }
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

    @Provides
    @Singleton
    fun provideRoutingApi(retrofit: Retrofit): RoutingApi = retrofit.create()
}