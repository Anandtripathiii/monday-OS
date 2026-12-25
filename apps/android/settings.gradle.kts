pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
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
