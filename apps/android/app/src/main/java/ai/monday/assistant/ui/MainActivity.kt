package ai.monday.assistant.ui

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import ai.monday.assistant.sync.MondayApiClient
import ai.monday.assistant.sync.MondayDeviceCapabilities
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private val micPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { _ ->
        // App remains usable via text commands and remote desktop dispatch even if denied
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val sharedText = if (intent?.action == Intent.ACTION_SEND) {
            intent.getStringExtra(Intent.EXTRA_TEXT) ?: ""
        } else {
            ""
        }

        setContent {
            MondayMobileScreen(
                initialCommand = sharedText,
                hasMicPermission = ContextCompat.checkSelfPermission(
                    this,
                    Manifest.permission.RECORD_AUDIO
                ) == PackageManager.PERMISSION_GRANTED,
                onRequestMic = { micPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO) }
            )
        }
    }
}

@Composable
fun MondayMobileScreen(
    initialCommand: String,
    hasMicPermission: Boolean,
    onRequestMic: () -> Unit
) {
    val scope = rememberCoroutineScope()
    var serverUrl by remember { mutableStateOf("http://10.0.2.2:8765") }
    var pairCode by remember { mutableStateOf("") }
    var commandText by remember { mutableStateOf(initialCommand) }
    var statusText by remember { mutableStateOf("MONDAY Mobile — Ready (Push-to-Talk & Text active)") }
    val client = remember(serverUrl) { MondayApiClient(serverUrl) }

    MaterialTheme(
        colorScheme = lightColorScheme(
            primary = Color(0xFF315C55),
            secondary = Color(0xFFDDE9E5),
            background = Color(0xFFF7F8FA),
            surface = Color(0xFFFFFFFF)
        )
    ) {
        Surface(modifier = Modifier.fillMaxSize()) {
            Column(
                modifier = Modifier.padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                Text("MONDAY", style = MaterialTheme.typography.headlineMedium, color = Color(0xFF315C55))
                Text("Just ask. Consider it done.", style = MaterialTheme.typography.bodySmall)

                OutlinedTextField(
                    value = serverUrl,
                    onValueChange = { serverUrl = it },
                    label = { Text("Desktop Host URL") },
                    modifier = Modifier.fillMaxWidth()
                )

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(
                        value = pairCode,
                        onValueChange = { pairCode = it },
                        label = { Text("6-Digit Pairing Code") },
                        modifier = Modifier.weight(1f)
                    )
                    Button(onClick = {
                        scope.launch(Dispatchers.IO) {
                            runCatching {
                                client.completePairing(pairCode, MondayDeviceCapabilities())
                            }.onSuccess {
                                statusText = "Paired successfully as ${it.optString("name")}"
                            }.onFailure {
                                statusText = "Pairing failed: ${it.message}"
                            }
                        }
                    }) { Text("Pair") }
                }

                OutlinedTextField(
                    value = commandText,
                    onValueChange = { commandText = it },
                    label = { Text("Voice or Text Command") },
                    modifier = Modifier.fillMaxWidth()
                )

                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = {
                        scope.launch(Dispatchers.IO) {
                            runCatching {
                                client.sendCommand(commandText)
                            }.onSuccess {
                                statusText = it.optString("reply", "Dispatched to desktop")
                            }.onFailure {
                                statusText = "Error: ${it.message}"
                            }
                        }
                    }) { Text("Send to Laptop") }

                    if (!hasMicPermission) {
                        OutlinedButton(onClick = onRequestMic) { Text("Enable Mic (Optional)") }
                    }
                }

                Text(statusText, style = MaterialTheme.typography.bodyMedium)
            }
        }
    }
}
