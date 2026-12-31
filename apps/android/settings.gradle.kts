pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.PREFER_SETTINGS)
    val storageUrl = System.getenv("FLUTTER_STORAGE_BASE_URL") ?: "https://storage.googleapis.com"
    val flutterAarRepo = file("../flutter_ui/build/host/outputs/repo")
    repositories {
        google()
        mavenCentral()
        maven(url = flutterAarRepo.toURI())
        maven(url = "$storageUrl/download.flutter.io")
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
