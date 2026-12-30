package ai.monday.assistant.ui

import android.content.Intent
import android.os.Bundle
import ai.monday.assistant.core.DiagnosticsLogStore
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel

/**
 * Hosts the Flutter Add-to-App UI while preserving all native Kotlin services
 * (Room E2E sync, Keystore config, overlays, IME, Accessibility, notifications).
 */
class MainActivity : FlutterActivity() {
    private val uiScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    override fun onCreate(savedInstanceState: Bundle?) {
        DiagnosticsLogStore.installCrashHandler(this)
        DiagnosticsLogStore.logEvent(this, "LIFECYCLE", "MainActivity (FlutterActivity) onCreate")
        super.onCreate(savedInstanceState)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val sharedText = if (intent?.action == Intent.ACTION_SEND) {
            intent.getStringExtra(Intent.EXTRA_TEXT) ?: ""
        } else {
            ""
        }
        val bridge = MondayFlutterBridge(
            activity = this,
            scope = uiScope,
            initialCommand = sharedText,
        )
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, MondayFlutterBridge.CHANNEL_NAME)
            .setMethodCallHandler(bridge)
    }

    override fun onDestroy() {
        uiScope.cancel()
        super.onDestroy()
    }
}
