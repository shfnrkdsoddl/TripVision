import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.hilt)
    alias(libs.plugins.ksp)
    alias(libs.plugins.room)
}

// API 키는 코드에 넣지 않고 local.properties(git 제외)에서 읽는다. (CLAUDE.md "작업 규칙")
val localProperties = Properties().apply {
    rootProject.file("local.properties").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

/** local.properties의 AI_SERVER_URL(있으면) 또는 기본값. Retrofit이 요구하는 끝의 /를 빠뜨려도 붙여 준다. */
fun aiServerUrl(default: String): String =
    (localProperties.getProperty("AI_SERVER_URL")?.trim()?.takeIf { it.isNotEmpty() } ?: default)
        .let { if (it.endsWith("/")) it else "$it/" }

android {
    namespace = "com.shp.tripvision"
    compileSdk {
        version = release(37)
    }

    defaultConfig {
        applicationId = "com.shp.tripvision"
        minSdk = 28
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"

        // Google 지도 키. Manifest의 ${MAPS_API_KEY}에 들어간다. 키가 없으면 지도만 빈 화면으로 나온다.
        manifestPlaceholders["MAPS_API_KEY"] = localProperties.getProperty("MAPS_API_KEY", "")

        // AI 서버 앱 키. 서버 .env의 APP_API_KEY와 같은 값 (서버 ai/guard.py가 X-App-Key 헤더로 확인).
        // 없으면 빈 값: 키를 검사하지 않는 로컬 서버에서만 동작한다.
        buildConfigField("String", "APP_API_KEY", "\"${localProperties.getProperty("APP_API_KEY", "")}\"")
    }


    // 업로드 키스토어. 파일은 저장소 밖, 비밀번호는 local.properties(git 제외).
    // 설정이 없으면(다른 PC 등) release는 서명 없이 만들어진다.
    signingConfigs {
        localProperties.getProperty("RELEASE_STORE_FILE")?.let { path ->
            create("release") {
                storeFile = file(path)
                storePassword = localProperties.getProperty("RELEASE_STORE_PASSWORD")
                keyAlias = localProperties.getProperty("RELEASE_KEY_ALIAS")
                keyPassword = localProperties.getProperty("RELEASE_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        // AI 서버 주소: local.properties의 AI_SERVER_URL이 있으면 그 값을 쓰고(PC 서버 ↔ 배포 서버를 코드 수정 없이 오간다),
        // 없으면 빌드 종류별 기본값을 쓴다. Retrofit baseUrl이라 끝에 /가 있어야 한다.
        debug {
            applicationIdSuffix = ".debug"
            // 기본: 개발 PC의 AI 서버. adb reverse tcp:8000 tcp:8000 으로 휴대폰의 요청을 PC로 넘긴다.
            buildConfigField("String", "AI_SERVER_URL", "\"${aiServerUrl("http://127.0.0.1:8000/")}\"")
        }
        release {
            // 기본: 배포 서버 (12-11, AWS EC2 시드니)
            buildConfigField("String", "AI_SERVER_URL", "\"${aiServerUrl("https://tripvision.duckdns.org/")}\"")
            signingConfig = signingConfigs.findByName("release")
            // 앱 전체에 R8 (축소·최적화·난독화). 12-12에 packageScope(라이브러리만)를 뺐다.
            optimization {
                enable = true
            }
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    // Room이 만드는 DB 스키마(JSON)를 git에 남긴다. 테이블을 바꿀 때 마이그레이션의 기준이 된다.
    room {
        schemaDirectory("$projectDir/schemas")
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material3.adaptive.navigation.suite)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.hilt.android)
    ksp(libs.hilt.compiler)
    implementation(libs.androidx.hilt.lifecycle.viewmodel.compose)
    implementation(libs.retrofit)
    implementation(libs.retrofit.converter.kotlinx.serialization)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.reorderable)
    implementation(libs.maps.compose)
    implementation(libs.androidx.room.runtime)
    ksp(libs.androidx.room.compiler)
    // 비 예보 확인을 주기적으로 (12-07). Worker에 Hilt로 의존성을 넣으려면 hilt-work + androidx.hilt 컴파일러
    implementation(libs.androidx.work.runtime.ktx)
    implementation(libs.androidx.hilt.work)
    ksp(libs.androidx.hilt.compiler)
    // 화면 모드(시스템/라이트/다크) 같은 앱 설정 저장 (12-09)
    implementation(libs.androidx.datastore.preferences)
    // 장소 사진 표시 (12-09). Coil 3은 네트워크 모듈을 따로 넣어야 URL 이미지를 받는다. Retrofit과 같은 OkHttp를 쓴다
    implementation(libs.coil.compose)
    implementation(libs.coil.network.okhttp)
    testImplementation(libs.junit)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.androidx.junit)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
    debugImplementation(libs.androidx.compose.ui.tooling)
    androidTestImplementation(libs.androidx.room.testing)
}