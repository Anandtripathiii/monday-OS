plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

android {
    namespace = "ai.monday.assistant"
    compileSdk = 36

    defaultConfig {
        applicationId = "ai.monday.assistant"
        minSdk = 28
        targetSdk = 36
        versionCode = 2
        versionName = "0.2.0"
    }

    signingConfigs {
        val ksPath = System.getenv("MONDAY_KEYSTORE_PATH")
        if (!ksPath.isNullOrBlank()) {
            create("release") {
                storeFile = file(ksPath)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            signingConfig = signingConfigs.findByName("release") ?: signingConfigs.getByName("debug")
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures {
        compose = true
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.coroutines.android)

    debugImplementation("ai.monday.assistant.monday_flutter_ui:flutter_debug:1.0")
    releaseImplementation("ai.monday.assistant.monday_flutter_ui:flutter_release:1.0")
    implementation(project(":core-ui"))
    implementation(project(":core-data"))
    implementation(project(":core-voice"))
    implementation(project(":core-agent"))
    implementation(project(":service-overlay"))
    implementation(project(":service-ime"))
    implementation(project(":service-access"))
    implementation(project(":service-notify"))

    testImplementation(libs.junit)
}
