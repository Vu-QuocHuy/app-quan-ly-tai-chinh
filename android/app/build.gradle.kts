import java.io.FileInputStream
import java.util.Properties

plugins {
    id("com.android.application")
    id("kotlin-android")
    // The Flutter Gradle Plugin must be applied after the Android and Kotlin Gradle plugins.
    id("dev.flutter.flutter-gradle-plugin")
}

val releaseSigningProperties = Properties()
val releaseSigningPropertiesFile = rootProject.file("key.properties")
if (releaseSigningPropertiesFile.isFile) {
    FileInputStream(releaseSigningPropertiesFile).use { input ->
        releaseSigningProperties.load(input)
    }
}

fun signingValue(environmentName: String, propertyName: String): String? {
    return System.getenv(environmentName)?.takeIf { it.isNotEmpty() }
        ?: releaseSigningProperties.getProperty(propertyName)?.takeIf { it.isNotEmpty() }
}

val releaseStoreFilePath = signingValue("ANDROID_KEYSTORE_PATH", "storeFile")
val releaseStorePassword = signingValue("ANDROID_KEYSTORE_PASSWORD", "storePassword")
val releaseKeyAlias = signingValue("ANDROID_KEY_ALIAS", "keyAlias")
val releaseKeyPassword = signingValue("ANDROID_KEY_PASSWORD", "keyPassword")
val releaseSigningConfigured = listOf(
    releaseStoreFilePath,
    releaseStorePassword,
    releaseKeyAlias,
    releaseKeyPassword,
).all { !it.isNullOrEmpty() }

val voiceBench = System.getenv("FINMI_VOICE_BENCH") == "1"
val ocrBench = System.getenv("FINMI_OCR_BENCH") == "1"

android {
    namespace = "vn.hoadoninsight.hoadon_insight"
    compileSdk = flutter.compileSdkVersion
    ndkVersion = "28.2.13676358"

    compileOptions {
        isCoreLibraryDesugaringEnabled = true
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = JavaVersion.VERSION_17.toString()
    }

    defaultConfig {
        applicationId = "vn.hoadoninsight.hoadon_insight"
        // You can update the following values to match your application needs.
        // For more information, see: https://flutter.dev/to/review-gradle-config.
        minSdk = flutter.minSdkVersion
        targetSdk = flutter.targetSdkVersion
        versionCode = flutter.versionCode
        versionName = flutter.versionName
        manifestPlaceholders["appLabel"] = "Finmi"
        // "" = the normal app; "before" / "after" = the two demo apps.
        buildConfigField("String", "DEMO_VARIANT", "\"\"")
    }

    buildFeatures {
        buildConfig = true
    }

    flavorDimensions += "environment"
    productFlavors {
        create("dev") {
            dimension = "environment"
            applicationIdSuffix = when {
                voiceBench -> ".dev.voicebench"
                ocrBench -> ".dev.ocrbench"
                else -> ".dev"
            }
            versionNameSuffix = "-dev"
        }
        create("staging") {
            dimension = "environment"
            applicationIdSuffix = ".staging"
            versionNameSuffix = "-staging"
        }
        create("production") {
            dimension = "environment"
        }
        // Demo pair (tool/demo/build_two_apps.ps1). `demoBefore` runs the FP32
        // models from src/demoBefore/assets, `demoAfter` the INT8 ones
        // with the V5C speech engine.
        create("demoBefore") {
            dimension = "environment"
            applicationIdSuffix = ".demo.before"
            versionNameSuffix = "-truoc"
            manifestPlaceholders["appLabel"] = "Trước tối ưu"
            buildConfigField("String", "DEMO_VARIANT", "\"before\"")
        }
        create("demoAfter") {
            dimension = "environment"
            applicationIdSuffix = ".demo.after"
            versionNameSuffix = "-sau"
            manifestPlaceholders["appLabel"] = "Sau tối ưu"
            buildConfigField("String", "DEMO_VARIANT", "\"after\"")
        }
    }

    if (voiceBench) {
        sourceSets.maybeCreate("devProfile").apply {
            assets.srcDir("../../build/voice_v1/assets")
            java.srcDir("src/voiceBench/kotlin")
            manifest.srcFile("src/voiceBench/AndroidManifest.xml")
        }
    }

    if (ocrBench) {
        sourceSets.maybeCreate("devDebug").apply {
            java.srcDir("src/ocrBench/kotlin")
            manifest.srcFile("src/ocrBench/AndroidManifest.xml")
        }
    }

    signingConfigs {
        if (releaseSigningConfigured) {
            create("release") {
                storeFile = file(releaseStoreFilePath!!)
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }
        }
    }

    buildTypes {
        release {
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
            signingConfig = if (releaseSigningConfigured) {
                signingConfigs.getByName("release")
            } else {
                null
            }
        }
    }
}

// Demo phones are arm64 and only that Dart code is built: drop the other ABIs.
androidComponents {
    onVariants { variant ->
        if (variant.flavorName in listOf("demoBefore", "demoAfter")) {
            variant.packaging.jniLibs.excludes.addAll(
                "lib/armeabi-v7a/**",
                "lib/x86/**",
                "lib/x86_64/**",
            )
        }
    }
}

// The "before" app never loads the INT8 recognizers: leave them out, so the two
// APK sizes compare like with like.
androidComponents {
    onVariants(selector().withFlavor("environment" to "demoBefore")) { variant ->
        variant.androidResources.ignoreAssetsPatterns.addAll(
            "!viesvtr_int8_static.onnx",
            "!layout_kie_int8.onnx",
            "!zipformer_encoder_int8.onnx",
            "!zipformer_decoder_int8.onnx",
            "!zipformer_joiner_int8.onnx",
        )
    }
}

val verifyReleaseSigning = tasks.register("verifyReleaseSigning") {
    doLast {
        if (!releaseSigningConfigured) {
            throw GradleException(
                "Release signing is not configured. Set ANDROID_KEYSTORE_PATH, " +
                    "ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS and " +
                    "ANDROID_KEY_PASSWORD, or create android/key.properties.",
            )
        }
        val keystore = file(releaseStoreFilePath!!)
        if (!keystore.isFile) {
            throw GradleException("Android keystore does not exist: ${keystore.path}")
        }
    }
}

tasks.configureEach {
    if (name != verifyReleaseSigning.name && name.contains("Release", ignoreCase = true)) {
        dependsOn(verifyReleaseSigning)
    }
}

dependencies {
    coreLibraryDesugaring("com.android.tools:desugar_jdk_libs:2.1.5")
    implementation("com.microsoft.onnxruntime:onnxruntime-android:1.20.0")
    implementation("androidx.exifinterface:exifinterface:1.3.7")
}

flutter {
    source = "../.."
}
