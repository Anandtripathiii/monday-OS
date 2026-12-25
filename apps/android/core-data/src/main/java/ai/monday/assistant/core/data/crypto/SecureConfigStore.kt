package ai.monday.assistant.core.data.crypto

import android.content.Context
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.util.concurrent.TimeUnit

data class DeveloperConfig(
    val supabaseUrl: String = "",
    val supabaseAnonKey: String = "",
    val googleWebClientId: String = "",
)

/**
 * Stores Supabase URL, Supabase anon key, and Google Web Client ID encrypted
 * via Android Keystore (E2ECrypto) so they can be changed at runtime without rebuilding.
 */
class SecureConfigStore(context: Context) {
    private val prefs = context.getSharedPreferences("monday_secure_config", Context.MODE_PRIVATE)
    private val http = OkHttpClient.Builder()
        .connectTimeout(6, TimeUnit.SECONDS)
        .readTimeout(8, TimeUnit.SECONDS)
        .build()

    fun load(): DeveloperConfig {
        return DeveloperConfig(
            supabaseUrl = readEncrypted("enc_supabase_url"),
            supabaseAnonKey = readEncrypted("enc_supabase_anon"),
            googleWebClientId = readEncrypted("enc_google_web_client"),
        )
    }

    fun save(config: DeveloperConfig) {
        writeEncrypted("enc_supabase_url", config.supabaseUrl.trim())
        writeEncrypted("enc_supabase_anon", config.supabaseAnonKey.trim())
        writeEncrypted("enc_google_web_client", config.googleWebClientId.trim())
    }

    private fun writeEncrypted(key: String, plain: String) {
        if (plain.isEmpty()) {
            prefs.edit().remove(key).apply()
            return
        }
        val wrapped = E2ECrypto.wrapDataKeyForStorage(plain)
        prefs.edit().putString(key, wrapped).apply()
    }

    private fun readEncrypted(key: String): String {
        val wrapped = prefs.getString(key, null) ?: return ""
        return runCatching { E2ECrypto.unwrapDataKeyFromStorage(wrapped) }.getOrDefault("")
    }

    suspend fun testSupabase(url: String, anonKey: String): Result<String> = withContext(Dispatchers.IO) {
        val cleanUrl = url.trim().trimEnd('/')
        val cleanKey = anonKey.trim()
        if (cleanUrl.isBlank() || !cleanUrl.startsWith("https://")) {
            return@withContext Result.failure(IllegalArgumentException("Enter a valid https:// Supabase URL."))
        }
        if (cleanKey.isBlank()) {
            return@withContext Result.failure(IllegalArgumentException("Enter your Supabase anon key."))
        }
        runCatching {
            val req = Request.Builder()
                .url("$cleanUrl/rest/v1/")
                .addHeader("apikey", cleanKey)
                .addHeader("Authorization", "Bearer $cleanKey")
                .get()
                .build()
            http.newCall(req).execute().use { resp ->
                if (resp.isSuccessful) {
                    "Supabase connected (HTTP ${resp.code})."
                } else {
                    throw IllegalStateException("Supabase returned HTTP ${resp.code}: ${resp.message}")
                }
            }
        }
    }
}
