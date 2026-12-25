package ai.monday.assistant.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import ai.monday.assistant.core.DiagnosticsLogStore
import ai.monday.assistant.core.ui.theme.MondayTheme

class MainActivity : ComponentActivity() {
    private val permLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { _ -> }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        DiagnosticsLogStore.installCrashHandler(this)
        DiagnosticsLogStore.logEvent(this, "LIFECYCLE", "MainActivity onCreate")

        val sharedText = if (intent?.action == Intent.ACTION_SEND) {
            intent.getStringExtra(Intent.EXTRA_TEXT) ?: ""
        } else {
            ""
        }

        setContent {
            MondayTheme {
                var showCrashPrompt by remember { mutableStateOf(DiagnosticsLogStore.hasPendingCrash(this@MainActivity)) }
                if (showCrashPrompt) {
                    Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                        Column(
                            modifier = Modifier.padding(24.dp),
                            verticalArrangement = Arrangement.spacedBy(14.dp),
                        ) {
                            Text("MONDAY recovered from an unexpected error", style = MaterialTheme.typography.headlineSmall)
                            Text(
                                "A redacted crash report was saved without your personal text or keys.",
                                style = MaterialTheme.typography.bodyMedium,
                            )
                            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                Button(onClick = {
                                    DiagnosticsLogStore.shareRedactedLogs(
                                        this@MainActivity,
                                        "Crash recovery screen",
                                    )
                                }) {
                                    Text("Send Logs")
                                }
                                OutlinedButton(onClick = {
                                    DiagnosticsLogStore.clearPendingCrash(this@MainActivity)
                                    showCrashPrompt = false
                                }) {
                                    Text("Continue")
                                }
                            }
                        }
                    }
                } else {
                    MondayAppScreen(
                        initialCommand = sharedText,
                        onRequestMicAndNotif = { requestRuntimePermissions() },
                    )
                }
            }
        }
    }

    private fun requestRuntimePermissions() {
        val req = mutableListOf<String>()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            req.add(Manifest.permission.RECORD_AUDIO)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            req.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (req.isNotEmpty()) {
            permLauncher.launch(req.toTypedArray())
        }
    }
}
