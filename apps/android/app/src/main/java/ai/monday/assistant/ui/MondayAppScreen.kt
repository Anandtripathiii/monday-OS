package ai.monday.assistant.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import ai.monday.assistant.core.DiagnosticsLogStore
import ai.monday.assistant.core.agent.AndroidAgentRouter
import ai.monday.assistant.core.data.auth.GoogleAuthManager
import ai.monday.assistant.core.data.crypto.DeveloperConfig
import ai.monday.assistant.core.data.crypto.E2ECrypto
import ai.monday.assistant.core.data.crypto.SecureConfigStore
import ai.monday.assistant.core.data.db.*
import ai.monday.assistant.core.data.sync.SupabaseRestSyncBackend
import ai.monday.assistant.core.data.sync.SyncEngine
import ai.monday.assistant.core.ui.components.MondayOrb
import ai.monday.assistant.core.ui.components.OrbVisualState
import ai.monday.assistant.core.ui.theme.CoralTokens
import ai.monday.assistant.core.voice.DictationPipeline
import ai.monday.assistant.service.overlay.CutoutHelper
import ai.monday.assistant.service.overlay.MondayOverlayForegroundService
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.util.UUID

enum class MondayPage(val title: String) {
    DASHBOARD("Dashboard"),
    INSIGHTS("Insights"),
    HISTORY("History"),
    DICTATION("Dictation"),
    AGENT("Agent"),
    APPS("Apps"),
    CALENDAR("Calendar"),
    TASKS("Tasks"),
    EXPENSES("Expenses"),
    NOTIFICATIONS("Notifications"),
    NOTES("Notes and Files"),
    DEVICES("Devices"),
    SETTINGS("Settings"),
    DIAGNOSTICS("Diagnostics"),
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MondayAppScreen(
    initialCommand: String = "",
    onRequestMicAndNotif: () -> Unit,
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val db = remember { MondayDatabase.get(context) }

    val prefs = remember { context.getSharedPreferences("monday_secure_prefs", Context.MODE_PRIVATE) }
    val configStore = remember { SecureConfigStore(context) }
    var devConfig by remember { mutableStateOf(configStore.load()) }
    val dataKey = remember {
        val wrapped = prefs.getString("wrapped_data_key", null)
        if (wrapped != null) {
            runCatching { E2ECrypto.unwrapDataKeyFromStorage(wrapped) }.getOrElse { E2ECrypto.generateDataKeyBase64() }
        } else {
            val fresh = E2ECrypto.generateDataKeyBase64()
            prefs.edit().putString("wrapped_data_key", E2ECrypto.wrapDataKeyForStorage(fresh)).apply()
            fresh
        }
    }

    val syncEngine = remember(devConfig) {
        SyncEngine(
            db = db,
            backend = SupabaseRestSyncBackend(
                supabaseUrl = devConfig.supabaseUrl,
                anonKey = devConfig.supabaseAnonKey,
                jwtProvider = { prefs.getString("supabase_jwt", "") ?: "" },
            ),
            dataKeyProvider = { dataKey },
            userIdProvider = { prefs.getString("google_sub", "local") ?: "local" },
        )
    }

    val notes by db.noteDao().observeAll().collectAsState(initial = emptyList())
    val tasks by db.taskDao().observeAll().collectAsState(initial = emptyList())
    val reminders by db.reminderDao().observeAll().collectAsState(initial = emptyList())
    val events by db.calendarDao().observeAll().collectAsState(initial = emptyList())
    val expenses by db.expenseDao().observeAll().collectAsState(initial = emptyList())
    val history by db.historyDao().observeAll().collectAsState(initial = emptyList())
    val outboxCount by db.outboxDao().observePendingCount().collectAsState(initial = 0)

    var currentPage by remember { mutableStateOf(MondayPage.AGENT) }
    var showMoreSheet by remember { mutableStateOf(false) }
    var commandInput by remember { mutableStateOf(initialCommand) }
    var lastReply by remember { mutableStateOf("Ready. Ask MONDAY or add tasks, notes, and events.") }
    var lastSyncError by remember { mutableStateOf("None") }
    var pendingConfirmCmd by remember { mutableStateOf<String?>(null) }

    Scaffold(
        containerColor = MaterialTheme.colorScheme.background,
        topBar = {
            TopAppBar(
                title = { Text(currentPage.title) },
                actions = {
                    if (outboxCount > 0) {
                        TextButton(onClick = { scope.launch(Dispatchers.IO) { syncEngine.flushOutbox() } }) {
                            Text("Sync ($outboxCount)", color = CoralTokens.CoralRed)
                        }
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                    titleContentColor = MaterialTheme.colorScheme.onBackground,
                ),
            )
        },
        bottomBar = {
            NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                val mainTabs = listOf(
                    MondayPage.DASHBOARD to Icons.Default.Dashboard,
                    MondayPage.AGENT to Icons.Default.AutoAwesome,
                    MondayPage.HISTORY to Icons.Default.History,
                    MondayPage.APPS to Icons.Default.Apps,
                )
                mainTabs.forEach { (page, icon) ->
                    NavigationBarItem(
                        selected = currentPage == page,
                        onClick = { currentPage = page },
                        icon = { Icon(icon, contentDescription = page.title) },
                        label = { Text(page.title, maxLines = 1) },
                    )
                }
                NavigationBarItem(
                    selected = showMoreSheet,
                    onClick = { showMoreSheet = true },
                    icon = { Icon(Icons.Default.MoreHoriz, contentDescription = "More") },
                    label = { Text("More") },
                )
            }
        },
    ) { pad ->
        Box(modifier = Modifier.fillMaxSize().padding(pad).padding(horizontal = 16.dp)) {
            when (currentPage) {
                MondayPage.DASHBOARD -> DashboardTab(tasks, notes, expenses, events) { currentPage = it }
                MondayPage.AGENT -> AgentTab(
                    commandInput = commandInput,
                    onCommandChange = { commandInput = it },
                    lastReply = lastReply,
                    pendingConfirm = pendingConfirmCmd,
                    onSend = {
                        val txt = commandInput.trim()
                        if (txt.isEmpty()) return@AgentTab
                        commandInput = ""
                        val routed = AndroidAgentRouter.route(txt)
                        if (routed.pendingConfirmSummary != null) {
                            pendingConfirmCmd = txt
                            lastReply = routed.reply
                        } else {
                            val execResult = routed.steps.firstOrNull()?.let {
                                AndroidAgentRouter.executeStep(context, it)
                            } ?: routed.reply
                            lastReply = execResult
                        }
                        scope.launch(Dispatchers.IO) {
                            db.historyDao().upsert(
                                HistoryEntryEntity(
                                    id = UUID.randomUUID().toString(),
                                    mode = "agent",
                                    title = txt,
                                    subtitle = lastReply,
                                    rawText = txt,
                                    finalText = lastReply,
                                )
                            )
                        }
                    },
                    onConfirm = {
                        val c = pendingConfirmCmd ?: return@AgentTab
                        pendingConfirmCmd = null
                        val res = AndroidAgentRouter.route(c)
                        lastReply = res.steps.firstOrNull()?.let { AndroidAgentRouter.executeStep(context, it) } ?: "Confirmed."
                    },
                    onCancel = {
                        pendingConfirmCmd = null
                        lastReply = "Cancelled."
                    },
                    onStartOverlay = {
                        if (!Settings.canDrawOverlays(context)) {
                            context.startActivity(
                                Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:${context.packageName}"))
                            )
                        } else {
                            ContextCompat.startForegroundService(context, Intent(context, MondayOverlayForegroundService::class.java))
                            lastReply = "Camera-cutout Dynamic Island & Quick Bubble active."
                        }
                    },
                )
                MondayPage.HISTORY -> HistoryTab(history)
                MondayPage.NOTES -> NotesTab(
                    notes = notes,
                    onAdd = { t, c ->
                        scope.launch(Dispatchers.IO) { syncEngine.saveNoteLocallyAndQueue(t, c) }
                    },
                )
                MondayPage.TASKS -> TasksTab(
                    tasks = tasks,
                    onAdd = { title ->
                        scope.launch(Dispatchers.IO) {
                            db.taskDao().upsert(TaskEntity(id = UUID.randomUUID().toString(), title = title))
                        }
                    },
                    onToggle = { t ->
                        scope.launch(Dispatchers.IO) {
                            val next = if (t.status == "done") "todo" else "done"
                            db.taskDao().upsert(t.copy(status = next, version = t.version + 1, clientUpdatedAt = System.currentTimeMillis()))
                        }
                    },
                )
                MondayPage.CALENDAR -> CalendarTab(events) { title, start ->
                    scope.launch(Dispatchers.IO) {
                        db.calendarDao().upsert(
                            CalendarEventEntity(id = UUID.randomUUID().toString(), title = title, startAtIso = start, endAtIso = start)
                        )
                    }
                }
                MondayPage.EXPENSES -> ExpensesTab(expenses) { title, amt ->
                    scope.launch(Dispatchers.IO) {
                        db.expenseDao().upsert(
                            ExpenseEntity(id = UUID.randomUUID().toString(), title = title, amount = amt, spentAtIso = "Today")
                        )
                    }
                }
                MondayPage.DICTATION -> DictationTab()
                MondayPage.DEVICES -> DevicesTab(outboxCount = outboxCount, onSyncNow = {
                    scope.launch(Dispatchers.IO) { syncEngine.flushOutbox() }
                })
                MondayPage.SETTINGS -> SettingsTab(
                    context = context,
                    devConfig = devConfig,
                    onSaveDevConfig = { updated ->
                        configStore.save(updated)
                        devConfig = updated
                    },
                    onTestSupabase = { url, key -> configStore.testSupabase(url, key) },
                    onRequestPerms = onRequestMicAndNotif,
                    onGoogleSignIn = { clientId ->
                        GoogleAuthManager(context).signInWithGoogle(clientId)
                    },
                )
                MondayPage.DIAGNOSTICS -> DiagnosticsTab(
                    context = context,
                    outboxCount = outboxCount,
                    lastSyncError = lastSyncError,
                )
                MondayPage.INSIGHTS -> SimpleListPage("Insights", listOf("Sessions: ${history.size}", "Open tasks: ${tasks.count { it.status != "done" }}", "Notes: ${notes.size}"))
                MondayPage.APPS -> SimpleListPage("Apps", listOf("Google Calendar", "Gmail", "Google Drive", "Slack", "Notion", "Linear", "Spotify", "Claude Code / Codex (via PC)"))
                MondayPage.NOTIFICATIONS -> SimpleListPage("Notifications", listOf("Notification Listener ready (local privacy-first grouping)"))
            }
        }
    }

    if (showMoreSheet) {
        ModalBottomSheet(onDismissRequest = { showMoreSheet = false }) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("All Pages", style = MaterialTheme.typography.titleMedium)
                MondayPage.entries.forEach { page ->
                    TextButton(
                        onClick = {
                            currentPage = page
                            showMoreSheet = false
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Text(page.title, modifier = Modifier.fillMaxWidth())
                    }
                }
            }
        }
    }
}

@Composable
private fun DashboardTab(tasks: List<TaskEntity>, notes: List<NoteEntity>, expenses: List<ExpenseEntity>, events: List<CalendarEventEntity>, onNav: (MondayPage) -> Unit) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        item {
            Card(onClick = { onNav(MondayPage.TASKS) }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp)) {
                    Text("Tasks", style = MaterialTheme.typography.titleMedium)
                    Text("${tasks.count { it.status != "done" }} open")
                }
            }
        }
        item {
            Card(onClick = { onNav(MondayPage.CALENDAR) }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp)) {
                    Text("Calendar", style = MaterialTheme.typography.titleMedium)
                    Text(events.firstOrNull()?.title ?: "No upcoming events")
                }
            }
        }
        item {
            Card(onClick = { onNav(MondayPage.NOTES) }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp)) {
                    Text("Notes (E2E Encrypted)", style = MaterialTheme.typography.titleMedium)
                    Text("${notes.size} notes saved locally")
                }
            }
        }
        item {
            Card(onClick = { onNav(MondayPage.EXPENSES) }, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp)) {
                    Text("Expenses", style = MaterialTheme.typography.titleMedium)
                    Text("Total: ${expenses.sumOf { it.amount }}")
                }
            }
        }
    }
}

@Composable
private fun AgentTab(
    commandInput: String,
    onCommandChange: (String) -> Unit,
    lastReply: String,
    pendingConfirm: String?,
    onSend: () -> Unit,
    onConfirm: () -> Unit,
    onCancel: () -> Unit,
    onStartOverlay: () -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Spacer(Modifier.height(12.dp))
        MondayOrb(state = OrbVisualState.STANDBY, size = 112.dp)
        Text(lastReply, style = MaterialTheme.typography.bodyMedium)

        if (pendingConfirm != null) {
            Card(modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Confirm action: $pendingConfirm")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = onConfirm) { Text("Confirm") }
                        OutlinedButton(onClick = onCancel) { Text("Cancel") }
                    }
                }
            }
        }

        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(
                value = commandInput,
                onValueChange = onCommandChange,
                placeholder = { Text("Ask MONDAY or control phone/PC...") },
                modifier = Modifier.weight(1f),
            )
            Button(onClick = onSend) { Text("Send") }
        }
        OutlinedButton(onClick = onStartOverlay) {
            Text("Enable Camera Dynamic Island & Bubble")
        }
    }
}

@Composable
private fun NotesTab(notes: List<NoteEntity>, onAdd: (String, String) -> Unit) {
    var title by remember { mutableStateOf("") }
    var body by remember { mutableStateOf("") }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(value = title, onValueChange = { title = it }, label = { Text("Title") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(value = body, onValueChange = { body = it }, label = { Text("Note") }, modifier = Modifier.fillMaxWidth())
        Button(onClick = {
            if (title.isNotBlank() || body.isNotBlank()) {
                onAdd(title.ifBlank { "Note" }, body)
                title = ""; body = ""
            }
        }) { Text("Save Encrypted Note") }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(notes, key = { it.id }) { n ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(n.title, style = MaterialTheme.typography.titleSmall)
                        Text(n.content, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@Composable
private fun TasksTab(tasks: List<TaskEntity>, onAdd: (String) -> Unit, onToggle: (TaskEntity) -> Unit) {
    var draft by remember { mutableStateOf("") }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(value = draft, onValueChange = { draft = it }, label = { Text("New task") }, modifier = Modifier.weight(1f))
            Button(onClick = { if (draft.isNotBlank()) { onAdd(draft.trim()); draft = "" } }) { Text("Add") }
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(tasks, key = { it.id }) { t ->
                Card(onClick = { onToggle(t) }, modifier = Modifier.fillMaxWidth()) {
                    Row(Modifier.padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = t.status == "done", onCheckedChange = { onToggle(t) })
                        Text(t.title)
                    }
                }
            }
        }
    }
}

@Composable
private fun CalendarTab(events: List<CalendarEventEntity>, onAdd: (String, String) -> Unit) {
    var title by remember { mutableStateOf("") }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(value = title, onValueChange = { title = it }, label = { Text("Event title") }, modifier = Modifier.weight(1f))
            Button(onClick = { if (title.isNotBlank()) { onAdd(title.trim(), "Today"); title = "" } }) { Text("Add") }
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(events, key = { it.id }) { e ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(e.title)
                        Text(e.startAtIso, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

@Composable
private fun ExpensesTab(expenses: List<ExpenseEntity>, onAdd: (String, Double) -> Unit) {
    var title by remember { mutableStateOf("") }
    var amt by remember { mutableStateOf("") }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        OutlinedTextField(value = title, onValueChange = { title = it }, label = { Text("Item") }, modifier = Modifier.fillMaxWidth())
        OutlinedTextField(value = amt, onValueChange = { amt = it }, label = { Text("Amount") }, modifier = Modifier.fillMaxWidth())
        Button(onClick = {
            val v = amt.toDoubleOrNull() ?: 0.0
            if (title.isNotBlank()) { onAdd(title.trim(), v); title = ""; amt = "" }
        }) { Text("Add Expense") }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(expenses, key = { it.id }) { ex ->
                Card(Modifier.fillMaxWidth()) {
                    Row(Modifier.padding(12.dp), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(ex.title)
                        Text("${ex.amount}")
                    }
                }
            }
        }
    }
}

@Composable
private fun HistoryTab(itemsList: List<HistoryEntryEntity>) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(itemsList, key = { it.id }) { h ->
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(12.dp)) {
                    Text(h.title, style = MaterialTheme.typography.titleSmall)
                    if (h.subtitle.isNotBlank()) Text(h.subtitle, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun DictationTab() {
    var sample by remember { mutableStateOf("umm Tuesday, sorry, Friday send my link pls") }
    val (cleaned, formatted) = remember(sample) { DictationPipeline.process(sample, "light", "chat") }
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("3-Step Dictation Cleanup (Shared PC + Android Spec)")
        OutlinedTextField(value = sample, onValueChange = { sample = it }, modifier = Modifier.fillMaxWidth())
        Text("Cleaned: $cleaned")
        Text("Final: $formatted", color = CoralTokens.CoralRed)
    }
}

@Composable
private fun DevicesTab(outboxCount: Int, onSyncNow: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("This Phone (Active)")
        Text("Pending E2E Outbox items: $outboxCount")
        Button(onClick = onSyncNow) { Text("Sync Now") }
    }
}

@Composable
private fun SettingsTab(
    context: Context,
    devConfig: DeveloperConfig,
    onSaveDevConfig: (DeveloperConfig) -> Unit,
    onTestSupabase: suspend (String, String) -> Result<String>,
    onRequestPerms: () -> Unit,
    onGoogleSignIn: suspend (String) -> Result<ai.monday.assistant.core.data.auth.GoogleSignInResult>,
) {
    val scope = rememberCoroutineScope()
    val micOk = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
    val overlayOk = Settings.canDrawOverlays(context)
    val notifOk = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED

    var sbUrl by remember(devConfig.supabaseUrl) { mutableStateOf(devConfig.supabaseUrl) }
    var sbAnon by remember(devConfig.supabaseAnonKey) { mutableStateOf(devConfig.supabaseAnonKey) }
    var googleId by remember(devConfig.googleWebClientId) { mutableStateOf(devConfig.googleWebClientId) }
    var devStatus by remember { mutableStateOf("") }

    LazyColumn(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { Text("Permissions Health", style = MaterialTheme.typography.titleMedium) }
        item { Text("Microphone: ${if (micOk) "Granted" else "Off"}") }
        item { Text("Notifications: ${if (notifOk) "Granted" else "Off"}") }
        item { Text("Display over other apps: ${if (overlayOk) "Granted" else "Off"}") }
        item { Button(onClick = onRequestPerms) { Text("Grant Mic & Notification Permissions") } }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedButton(onClick = {
                    context.startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:${context.packageName}")))
                }) { Text("Overlay") }
                OutlinedButton(onClick = {
                    context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
                }) { Text("Accessibility") }
                OutlinedButton(onClick = {
                    context.startActivity(Intent(Settings.ACTION_INPUT_METHOD_SETTINGS))
                }) { Text("Keyboard") }
            }
        }
        item { HorizontalDivider(modifier = Modifier.padding(vertical = 6.dp)) }
        item { Text("Developer (Encrypted on Device)", style = MaterialTheme.typography.titleMedium) }
        item {
            OutlinedTextField(
                value = sbUrl,
                onValueChange = { sbUrl = it },
                label = { Text("Supabase URL") },
                placeholder = { Text("https://xxxx.supabase.co") },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item {
            OutlinedTextField(
                value = sbAnon,
                onValueChange = { sbAnon = it },
                label = { Text("Supabase Anon Key") },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item {
            OutlinedTextField(
                value = googleId,
                onValueChange = { googleId = it },
                label = { Text("Google Web Client ID") },
                modifier = Modifier.fillMaxWidth(),
            )
        }
        item {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {
                    onSaveDevConfig(DeveloperConfig(sbUrl, sbAnon, googleId))
                    devStatus = "Saved encrypted in Android Keystore."
                }) { Text("Save") }
                OutlinedButton(onClick = {
                    devStatus = "Testing Supabase..."
                    scope.launch {
                        val res = onTestSupabase(sbUrl, sbAnon)
                        devStatus = res.fold(onSuccess = { it }, onFailure = { it.message ?: "Supabase test failed" })
                    }
                }) { Text("Test Supabase") }
            }
        }
        item {
            OutlinedButton(onClick = {
                devStatus = "Testing Google Sign-In..."
                scope.launch {
                    val res = onGoogleSignIn(googleId.trim())
                    devStatus = res.fold(
                        onSuccess = { "Google Sign-In OK: ${it.email}" },
                        onFailure = { "Google Sign-In error: ${it.message}" },
                    )
                }
            }) { Text("Test Google Sign-In") }
        }
        if (devStatus.isNotBlank()) {
            item { Text(devStatus, color = CoralTokens.CoralRed, style = MaterialTheme.typography.bodySmall) }
        }
    }
}

@Composable
private fun DiagnosticsTab(context: Context, outboxCount: Int, lastSyncError: String) {
    val micOk = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
    val overlayOk = Settings.canDrawOverlays(context)
    val notifOk = Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
        ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
    val accessEnabled = (Settings.Secure.getString(context.contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: "")
        .contains(context.packageName)
    val cutout = remember { CutoutHelper.resolveTopCutout(context) }
    val appVersion = remember {
        runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: "0.2.0" }.getOrDefault("0.2.0")
    }
    val summary = remember(micOk, overlayOk, notifOk, accessEnabled, outboxCount, lastSyncError) {
        buildString {
            appendLine("App Version: $appVersion (SDK ${Build.VERSION.SDK_INT})")
            appendLine("Mic: $micOk | Notifications: $notifOk")
            appendLine("Overlay: $overlayOk | Accessibility: $accessEnabled")
            appendLine("Cutout: ${if (cutout.hasHardwareCutout) "Hardware" else "Virtual"} bounds=${cutout.rect.toShortString()}")
            appendLine("Sync outbox pending: $outboxCount | Last sync error: $lastSyncError")
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("System Diagnostics", style = MaterialTheme.typography.titleMedium)
        Card(Modifier.fillMaxWidth()) {
            Text(summary.trim(), modifier = Modifier.padding(14.dp), style = MaterialTheme.typography.bodySmall)
        }
        Button(onClick = { DiagnosticsLogStore.shareRedactedLogs(context, summary) }) {
            Text("Share logs")
        }
    }
}

@Composable
private fun SimpleListPage(title: String, rows: List<String>) {
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(rows) { r ->
            Card(Modifier.fillMaxWidth()) { Text(r, modifier = Modifier.padding(14.dp)) }
        }
    }
}
