package ai.monday.assistant.core

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import androidx.core.content.FileProvider
import java.io.File
import java.io.PrintWriter
import java.io.StringWriter
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object DiagnosticsLogStore {
    private const val CRASH_FILE = "monday_crash_last.txt"
    private const val LOG_FILE = "monday_diagnostics.log"

    private val BEARER_RE = Regex("Bearer\\s+[A-Za-z0-9._\\-]+", RegexOption.IGNORE_CASE)
    private val GROQ_RE = Regex("gsk_[A-Za-z0-9_\\-]+")
    private val SB_KEY_RE = Regex("sb_(?:publishable|secret)_[A-Za-z0-9_\\-]+")
    private val JWT_RE = Regex("eyJ[A-Za-z0-9_\\-]+\\.[A-Za-z0-9_\\-]+\\.[A-Za-z0-9_\\-]+")
    private val EMAIL_RE = Regex("[A-Za-z0-9._%+\\-]+@[A-Za-z0-9.\\-]+\\.[A-Za-z]{2,}")

    fun redact(raw: String): String {
        var s = BEARER_RE.replace(raw, "Bearer [REDACTED]")
        s = GROQ_RE.replace(s, "gsk_[REDACTED]")
        s = SB_KEY_RE.replace(s, "sb_[REDACTED]")
        s = JWT_RE.replace(s, "[JWT_REDACTED]")
        s = EMAIL_RE.replace(s, "[EMAIL_REDACTED]")
        return s
    }

    fun logEvent(context: Context, tag: String, message: String) {
        val ts = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())
        val line = "$ts [$tag] ${redact(message)}\n"
        runCatching {
            val f = File(context.filesDir, LOG_FILE)
            if (f.exists() && f.length() > 128_000) {
                f.writeText(f.readText().takeLast(64_000))
            }
            f.appendText(line)
        }
    }

    fun readRecentLogs(context: Context, maxLines: Int = 80): List<String> {
        val f = File(context.filesDir, LOG_FILE)
        if (!f.exists()) return emptyList()
        return runCatching {
            f.readLines()
                .filter { it.isNotBlank() }
                .takeLast(maxLines)
                .map { redact(it) }
                .reversed()
        }.getOrDefault(emptyList())
    }

    fun clearLogs(context: Context) {
        runCatching { File(context.filesDir, LOG_FILE).delete() }
    }

    fun logSizeBytes(context: Context): Long {
        val f = File(context.filesDir, LOG_FILE)
        return if (f.exists()) f.length() else 0L
    }

    fun installCrashHandler(context: Context) {
        val appCtx = context.applicationContext
        val prev = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
            runCatching {
                val sw = StringWriter()
                throwable.printStackTrace(PrintWriter(sw))
                val ts = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date())
                val report = buildString {
                    appendLine("Time: $ts")
                    appendLine("Thread: ${thread.name}")
                    appendLine("Device: ${Build.MANUFACTURER} ${Build.MODEL} (SDK ${Build.VERSION.SDK_INT})")
                    appendLine(redact(sw.toString()))
                }
                File(appCtx.filesDir, CRASH_FILE).writeText(report)
                logEvent(appCtx, "CRASH", report.take(1500))
            }
            prev?.uncaughtException(thread, throwable)
        }
    }

    fun hasPendingCrash(context: Context): Boolean = File(context.filesDir, CRASH_FILE).exists()

    fun readPendingCrash(context: Context): String {
        val f = File(context.filesDir, CRASH_FILE)
        return if (f.exists()) redact(f.readText()) else ""
    }

    fun clearPendingCrash(context: Context) {
        File(context.filesDir, CRASH_FILE).delete()
    }

    fun shareRedactedLogs(context: Context, summaryHeader: String) {
        val outDir = File(context.cacheDir, "logs").apply { mkdirs() }
        val outFile = File(outDir, "monday-diagnostics.log")
        val logBody = runCatching { File(context.filesDir, LOG_FILE).readText() }.getOrDefault("")
        val crashBody = readPendingCrash(context)
        val combined = buildString {
            appendLine("=== MONDAY Diagnostics (Redacted) ===")
            appendLine(redact(summaryHeader))
            if (crashBody.isNotBlank()) {
                appendLine("\n=== Last Crash ===")
                appendLine(redact(crashBody))
            }
            appendLine("\n=== Recent Events ===")
            appendLine(redact(logBody.takeLast(32_000)))
        }
        outFile.writeText(combined)
        val uri: Uri = FileProvider.getUriForFile(context, "${context.packageName}.fileprovider", outFile)
        val share = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_SUBJECT, "MONDAY Android Diagnostics")
            putExtra(Intent.EXTRA_STREAM, uri)
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(share, "Share MONDAY Logs"))
    }
}
