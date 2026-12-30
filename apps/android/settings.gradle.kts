pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.PREFER_PROJECT)
    val storageUrl = System.getenv("FLUTTER_STORAGE_BASE_URL") ?: "https://storage.googleapis.com"
    repositories {
        google()
        mavenCentral()
        maven("$storageUrl/download.flutter.io")
    }
}
rootProject.name = "MONDAY-Android"
include(
    ":app",
    ":core-ui",
    ":core-data",
    ":core-voice",
    ":core-agent",
    ":service-overlay",
    ":service-ime",
    ":service-access",
    ":service-notify"
)

val flutterInclude = file("../flutter_ui/.android/include_flutter.groovy")
if (flutterInclude.exists()) {
    apply(from = flutterInclude)
}
