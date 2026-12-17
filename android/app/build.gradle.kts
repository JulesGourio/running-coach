import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.chaquopy)
    alias(libs.plugins.roborazzi)
}

android {
    namespace = "fr.julesgourio.coach"
    compileSdk = 36

    defaultConfig {
        applicationId = "fr.julesgourio.coach"
        minSdk = 26
        targetSdk = 36
        // CI sets the run number so every APK installs over the previous one.
        versionCode = (System.getenv("GITHUB_RUN_NUMBER") ?: "1").toInt()
        versionName = "0.1." + (System.getenv("GITHUB_RUN_NUMBER") ?: "0")
        ndk {
            // Every recent phone; COACH_EMULATEUR=1 adds the PC emulator (Chaquopy has pandas for both).
            abiFilters += listOf("arm64-v8a")
            if (System.getenv("COACH_EMULATEUR") != null) abiFilters += "x86_64"
        }
    }

    // Signing key: never stored in the repository. Set ANDROID_KEYSTORE_FILE, ANDROID_KEYSTORE_PASSWORD,
    // ANDROID_KEY_ALIAS and ANDROID_KEY_PASSWORD (GitHub secrets in CI) to sign every build with your own key, so a new
    // APK updates the app instead of requiring an uninstall that would erase its data. Without them, Android's
    // standard debug key is used. See android/README.md.
    // a secret that is not set reaches the build as an empty string in CI: empty counts as missing
    fun env(k: String) = System.getenv(k)?.takeIf { it.isNotBlank() }
    val keystorePath = env("ANDROID_KEYSTORE_FILE")
    signingConfigs {
        if (keystorePath != null) {
            create("coach") {
                storeFile = file(keystorePath)
                storePassword = env("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = env("ANDROID_KEY_ALIAS") ?: "coach"
                keyPassword = env("ANDROID_KEY_PASSWORD") ?: env("ANDROID_KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        debug {
            signingConfigs.findByName("coach")?.let { signingConfig = it }
        }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.findByName("coach") ?: signingConfigs.getByName("debug")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    testOptions {
        unitTests.isIncludeAndroidResources = true
        // Captures d'écran (src/test) : variables COACH_ECRANS (JSON de `scripts/ecrans_json.py`) et
        // COACH_CAPTURES (dossier des PNG), voir android/README.md.
        unitTests.isReturnDefaultValues = true
        unitTests.all { test ->
            // the Android jars Robolectric downloads: another Maven repository when Central refuses (ROBOLECTRIC_REPO)
            System.getenv("ROBOLECTRIC_REPO")?.let { test.systemProperty("robolectric.dependency.repo.url", it) }
            listOf("COACH_ECRANS", "COACH_CAPTURES").forEach { k -> System.getenv(k)?.let { test.environment(k, it) } }
        }
    }
    packaging {
        resources.excludes += "/META-INF/{AL2.0,LGPL2.1}"
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

// The Python engine is the repository's own `coach` package, copied at build time (never duplicated in git).
// PC-only modules stay out: the web server, the command line, the MCP server and its COROS client.
val copyEngine by tasks.registering(Sync::class) {
    from(rootProject.file("../coach")) {
        exclude("**/__pycache__/**", "web/**", "mcp_server.py", "api.py", "cli.py", "sources/coros_mcp.py")
    }
    into(layout.buildDirectory.dir("python-src/coach"))
}
tasks.named("preBuild") { dependsOn(copyEngine) }
// Chaquopy's merge{Variant}PythonSources tasks read that copy.
tasks.matching { it.name.startsWith("merge") && it.name.endsWith("PythonSources") }.configureEach {
    dependsOn(copyEngine)
}

chaquopy {
    defaultConfig {
        version = "3.13"
        System.getenv("COACH_PYTHON")?.let { buildPython(it) }  // a Python 3.13 that is not on the PATH
        pip {
            // Les captures d'écran (COACH_SANS_PYTHON=1) n'exécutent pas le moteur.
            if (System.getenv("COACH_SANS_PYTHON") == null) {
                install("-r", "requirements.txt")
            }
        }
    }
    sourceSets {
        getByName("main") {
            srcDir(layout.buildDirectory.dir("python-src"))
        }
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.fragment.ktx)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    implementation(libs.androidx.compose.material.icons)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.androidx.work.runtime.ktx)
    implementation(libs.androidx.biometric)
    implementation(libs.androidx.glance.appwidget)
    debugImplementation(libs.androidx.compose.ui.tooling)
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.roborazzi)
    testImplementation(libs.roborazzi.compose)
    testImplementation(libs.androidx.compose.ui.test.junit4)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
}

// Un APK sans moteur Python (captures d'écran) ne doit jamais être livré : échec explicite en release.
if (System.getenv("COACH_SANS_PYTHON") != null) {
    tasks.matching { it.name.contains("Release") && (it.name.startsWith("assemble") || it.name.startsWith("bundle")) }
        .configureEach {
            doFirst { throw GradleException("COACH_SANS_PYTHON n'est pas permis pour une version release (moteur Python absent).") }
        }
}
