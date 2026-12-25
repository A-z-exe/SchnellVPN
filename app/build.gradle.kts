plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.schnellvpn.app"
    compileSdk = 36
    ndkVersion = "26.3.11579264"

    defaultConfig {
        applicationId = "com.schnellvpn.app"
        minSdk = 24
        targetSdk = 36
        // versionName must always equal the release tag (one number for every
        // platform); the workflows' "Version sync check" step enforces this on tags.
        versionCode = 50
        versionName = "1.7.27"

        // ABI coverage is defined by `splits.abi` below (one APK per ABI).
        // Do not also set ndk.abiFilters here: recent AGP rejects having both.
        // Android 8–17+: real phones are arm64/armeabi, emulators are x86_64/x86.
    }

    // Two distribution channels from one codebase:
    //  - github: direct APK releases from GitHub (includes the built-in APK
    //            updater and the accessibility-based auto-connect trigger).
    //  - play:   Google Play build (AAB). Play policy forbids self-updating
    //            APKs and restricts accessibility automation, so those are
    //            removed in `src/play/AndroidManifest.xml` and the update flow
    //            uses Play In-App Updates instead.
    flavorDimensions += "distribution"
    productFlavors {
        create("github") {
            dimension = "distribution"
            buildConfigField("boolean", "DISTRIBUTION_PLAY", "false")
        }
        create("play") {
            dimension = "distribution"
            buildConfigField("boolean", "DISTRIBUTION_PLAY", "true")
        }
    }

    // One APK per ABI keeps the phone download around 65 MB instead of 170 MB.
    // AAB (bundlePlayRelease) ignores this and lets Play split by ABI itself.
    splits {
        abi {
            isEnable = true
            reset()
            include("armeabi-v7a", "arm64-v8a", "x86", "x86_64")
            isUniversalApk = false
        }
    }

    externalNativeBuild {
        ndkBuild {
            path = file("src/main/jni/Android.mk")
        }
    }

    signingConfigs {
        create("release") {
            val ksPath = System.getenv("RELEASE_KEYSTORE")
            if (!ksPath.isNullOrBlank() && file(ksPath).exists()) {
                storeFile = file(ksPath)
                storePassword = System.getenv("RELEASE_STORE_PASSWORD")
                keyAlias = System.getenv("RELEASE_KEY_ALIAS")
                keyPassword = System.getenv("RELEASE_KEY_PASSWORD")
                storeType = "PKCS12"
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            val ksPath = System.getenv("RELEASE_KEYSTORE")
            signingConfig =
                if (!ksPath.isNullOrBlank() && file(ksPath).exists())
                    signingConfigs.getByName("release")
                else
                    signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    testOptions { unitTests.isReturnDefaultValues = true }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    composeOptions { kotlinCompilerExtensionVersion = "1.5.14" }
}

dependencies {
    implementation(files("libs/libv2ray.aar"))
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation(platform("androidx.compose:compose-bom:2024.06.00"))
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.animation:animation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    // QR scanner (own camera screen, no Google Play services needed)
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
    // Google Play build only: Play In-App Updates (immediate flow) replaces the
    // GitHub APK self-updater, which Play policy does not allow.
    "playImplementation"("com.google.android.play:app-update:2.1.0")

    testImplementation("junit:junit:4.13.2")
    // real org.json for JVM unit tests (android.jar only contains throwing stubs)
    testImplementation("org.json:json:20240303")
}
