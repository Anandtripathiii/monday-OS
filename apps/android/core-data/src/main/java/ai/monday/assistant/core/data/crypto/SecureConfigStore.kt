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
        writeEncrypted("enc_supabase_url", config.supabaseUrl.trim().trimEnd('/'))
        writeEncrypted("enc_supabase_anon", config.supabaseAnonKey.trim())
        writeEncrypted("enc_google_web_client", config.googleWebClientId.trim())
    }

    fun clear() {
        prefs.edit()
            .remove("enc_supabase_url")
            .remove("enc_supabase_anon")
            .remove("enc_google_web_client")
            .apply()
    }

    fun maskedAnonKey(raw: String = load().supabaseAnonKey): String {
        val k = raw.trim()
        if (k.isEmpty()) return ""
        return if (k.length <= 10) "••••" else "${k.take(6)}••••${k.takeLast(4)}"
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
            val baseStatus = http.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) {
                    val body = resp.body?.string()?.take(180).orEmpty()
                    throw IllegalStateException("Supabase returned HTTP ${resp.code}: ${body.ifBlank { resp.message }}")
                }
                resp.code
            }
            // Verify the notes table from 20261225000001_monday_sync_schema.sql exists and RLS responds cleanly
            val tableReq = Request.Builder()
                .url("$cleanUrl/rest/v1/notes?select=id&limit=1")
                .addHeader("apikey", cleanKey)
                .addHeader("Authorization", "Bearer $cleanKey")
                .get()
                .build()
            val tableMsg = http.newCall(tableReq).execute().use { resp ->
                when (resp.code) {
                    in 200..299 -> "notes table reachable (HTTP ${resp.code})"
                    401, 403 -> "RLS active on notes (HTTP ${resp.code}, sign in required)"
                    404 -> "notes table missing — run supabase/migrations/20261225000001_monday_sync_schema.sql"
                    else -> "notes probe HTTP ${resp.code}"
                }
            }
            "Supabase connected (HTTP $baseStatus) · $tableMsg."
        }
    }
}
