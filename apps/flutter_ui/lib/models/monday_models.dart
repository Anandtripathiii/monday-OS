// Strongly typed models shared between Flutter UI and Kotlin native bridge.

enum MondayPage {
  dashboard('Dashboard'),
  insights('Insights'),
  history('History'),
  dictation('Dictation'),
  agent('Agent'),
  apps('Apps'),
  calendar('Calendar'),
  tasks('Tasks'),
  expenses('Expenses'),
  notifications('Notifications'),
  notes('Notes and Files'),
  devices('Devices & Sync'),
  settings('Settings'),
  diagnostics('Diagnostics');

  const MondayPage(this.title);
  final String title;
}

class NoteItem {
  const NoteItem({
    required this.id,
    required this.title,
    required this.content,
    required this.updatedAt,
    this.version = 1,
  });

  final String id;
  final String title;
  final String content;
  final int updatedAt;
  final int version;

  factory NoteItem.fromMap(Map<Object?, Object?> m) => NoteItem(
        id: '${m['id'] ?? ''}',
        title: '${m['title'] ?? 'Note'}',
        content: '${m['content'] ?? ''}',
        updatedAt: _toInt(m['clientUpdatedAt'] ?? m['updatedAt']),
        version: _toInt(m['version'], fallback: 1),
      );
}

class TaskItem {
  const TaskItem({
    required this.id,
    required this.title,
    required this.status,
    this.priority = 'medium',
    this.dueAt = '',
    this.version = 1,
  });

  final String id;
  final String title;
  final String status;
  final String priority;
  final String dueAt;
  final int version;

  bool get isDone => status == 'done';

  factory TaskItem.fromMap(Map<Object?, Object?> m) => TaskItem(
        id: '${m['id'] ?? ''}',
        title: '${m['title'] ?? 'Task'}',
        status: '${m['status'] ?? 'todo'}',
        priority: '${m['priority'] ?? 'medium'}',
        dueAt: '${m['dueAt'] ?? ''}',
        version: _toInt(m['version'], fallback: 1),
      );
}

class ReminderItem {
  const ReminderItem({
    required this.id,
    required this.title,
    this.triggerAtMillis = 0,
    this.completed = false,
  });

  final String id;
  final String title;
  final int triggerAtMillis;
  final bool completed;

  factory ReminderItem.fromMap(Map<Object?, Object?> m) => ReminderItem(
        id: '${m['id'] ?? ''}',
        title: '${m['title'] ?? 'Reminder'}',
        triggerAtMillis: _toInt(m['triggerAtMillis']),
        completed: m['completed'] == true,
      );
}

class CalendarEventItem {
  const CalendarEventItem({
    required this.id,
    required this.title,
    required this.startAtIso,
    required this.endAtIso,
    this.source = 'local',
  });

  final String id;
  final String title;
  final String startAtIso;
  final String endAtIso;
  final String source;

  factory CalendarEventItem.fromMap(Map<Object?, Object?> m) =>
      CalendarEventItem(
        id: '${m['id'] ?? ''}',
        title: '${m['title'] ?? 'Event'}',
        startAtIso: '${m['startAtIso'] ?? 'Today'}',
        endAtIso: '${m['endAtIso'] ?? 'Today'}',
        source: '${m['source'] ?? 'local'}',
      );
}

class ExpenseItem {
  const ExpenseItem({
    required this.id,
    required this.title,
    required this.amount,
    this.category = 'General',
    this.spentAtIso = 'Today',
  });

  final String id;
  final String title;
  final double amount;
  final String category;
  final String spentAtIso;

  factory ExpenseItem.fromMap(Map<Object?, Object?> m) => ExpenseItem(
        id: '${m['id'] ?? ''}',
        title: '${m['title'] ?? 'Expense'}',
        amount: _toDouble(m['amount']),
        category: '${m['category'] ?? 'General'}',
        spentAtIso: '${m['spentAtIso'] ?? 'Today'}',
      );
}

class HistoryItem {
  const HistoryItem({
    required this.id,
    required this.mode,
    required this.title,
    this.subtitle = '',
    this.appName = 'MONDAY Phone',
    this.flaggedWrong = false,
    this.updatedAt = 0,
  });

  final String id;
  final String mode;
  final String title;
  final String subtitle;
  final String appName;
  final bool flaggedWrong;
  final int updatedAt;

  factory HistoryItem.fromMap(Map<Object?, Object?> m) => HistoryItem(
        id: '${m['id'] ?? ''}',
        mode: '${m['mode'] ?? 'agent'}',
        title: '${m['title'] ?? ''}',
        subtitle: '${m['subtitle'] ?? ''}',
        appName: '${m['appName'] ?? 'MONDAY Phone'}',
        flaggedWrong: m['flaggedWrong'] == true,
        updatedAt: _toInt(m['clientUpdatedAt'] ?? m['updatedAt']),
      );
}

class DeviceItem {
  const DeviceItem({
    required this.id,
    required this.name,
    required this.platform,
    this.lastSeenAt = 0,
    this.isCurrent = false,
  });

  final String id;
  final String name;
  final String platform;
  final int lastSeenAt;
  final bool isCurrent;

  factory DeviceItem.fromMap(Map<Object?, Object?> m) => DeviceItem(
        id: '${m['id'] ?? ''}',
        name: '${m['name'] ?? 'Device'}',
        platform: '${m['platform'] ?? 'android'}',
        lastSeenAt: _toInt(m['lastSeenAt']),
        isCurrent: m['isCurrent'] == true,
      );
}

class AppPrefs {
  const AppPrefs({
    this.userName = 'Friend',
    this.themeMode = 'dark',
    this.privateMode = false,
    this.currencySymbol = '₹',
    this.dictationLevel = 'light',
    this.dictationLang = 'hinglish',
  });

  final String userName;
  final String themeMode; // 'dark' | 'light' | 'system'
  final bool privateMode;
  final String currencySymbol;
  final String dictationLevel;
  final String dictationLang;

  AppPrefs copyWith({
    String? userName,
    String? themeMode,
    bool? privateMode,
    String? currencySymbol,
    String? dictationLevel,
    String? dictationLang,
  }) =>
      AppPrefs(
        userName: userName ?? this.userName,
        themeMode: themeMode ?? this.themeMode,
        privateMode: privateMode ?? this.privateMode,
        currencySymbol: currencySymbol ?? this.currencySymbol,
        dictationLevel: dictationLevel ?? this.dictationLevel,
        dictationLang: dictationLang ?? this.dictationLang,
      );

  factory AppPrefs.fromMap(Map<Object?, Object?> m) => AppPrefs(
        userName: '${m['userName'] ?? 'Friend'}',
        themeMode: '${m['themeMode'] ?? 'dark'}',
        privateMode: m['privateMode'] == true,
        currencySymbol: '${m['currencySymbol'] ?? '₹'}',
        dictationLevel: '${m['dictationLevel'] ?? 'light'}',
        dictationLang: '${m['dictationLang'] ?? 'hinglish'}',
      );
}

class ConnectorInfo {
  const ConnectorInfo({
    required this.id,
    required this.name,
    required this.category,
    required this.description,
    required this.statusLabel,
    required this.setupSteps,
    this.isPcOnly = false,
    this.hasPublicApi = true,
  });

  final String id;
  final String name;
  final String category; // Google | Productivity | Comms | AI & CLI
  final String description;
  final String statusLabel;
  final String setupSteps;
  final bool isPcOnly;
  final bool hasPublicApi;
}

class DeveloperConfigData {
  const DeveloperConfigData({
    this.supabaseUrl = '',
    this.supabaseAnonKey = '',
    this.googleWebClientId = '',
    this.maskedAnonKey = '',
  });

  final String supabaseUrl;
  final String supabaseAnonKey;
  final String googleWebClientId;
  final String maskedAnonKey;

  bool get isSupabaseConfigured =>
      supabaseUrl.trim().startsWith('https://') &&
      supabaseAnonKey.trim().isNotEmpty;

  factory DeveloperConfigData.fromMap(Map<Object?, Object?> m) =>
      DeveloperConfigData(
        supabaseUrl: '${m['supabaseUrl'] ?? ''}',
        supabaseAnonKey: '${m['supabaseAnonKey'] ?? ''}',
        googleWebClientId: '${m['googleWebClientId'] ?? ''}',
        maskedAnonKey: '${m['maskedAnonKey'] ?? ''}',
      );
}

class PermissionHealth {
  const PermissionHealth({
    this.mic = false,
    this.notifications = false,
    this.overlay = false,
    this.accessibility = false,
    this.keyboard = false,
  });

  final bool mic;
  final bool notifications;
  final bool overlay;
  final bool accessibility;
  final bool keyboard;

  int get grantedCount =>
      (mic ? 1 : 0) +
      (notifications ? 1 : 0) +
      (overlay ? 1 : 0) +
      (accessibility ? 1 : 0) +
      (keyboard ? 1 : 0);

  factory PermissionHealth.fromMap(Map<Object?, Object?> m) => PermissionHealth(
        mic: m['mic'] == true,
        notifications: m['notifications'] == true,
        overlay: m['overlay'] == true,
        accessibility: m['accessibility'] == true,
        keyboard: m['keyboard'] == true,
      );
}

class SyncStatusData {
  const SyncStatusData({
    this.outboxCount = 0,
    this.failedCount = 0,
    this.lastSyncedAtMs = 0,
    this.lastError = 'None',
    this.lastPushed = 0,
    this.lastPulled = 0,
    this.userId = 'local',
    this.hasSessionJwt = false,
  });

  final int outboxCount;
  final int failedCount;
  final int lastSyncedAtMs;
  final String lastError;
  final int lastPushed;
  final int lastPulled;
  final String userId;
  final bool hasSessionJwt;

  bool get hasError => lastError.isNotEmpty && lastError != 'None';

  factory SyncStatusData.fromMap(Map<Object?, Object?> m) => SyncStatusData(
        outboxCount: _toInt(m['outboxCount']),
        failedCount: _toInt(m['failedCount']),
        lastSyncedAtMs: _toInt(m['lastSyncedAtMs']),
        lastError: '${m['lastError'] ?? 'None'}',
        lastPushed: _toInt(m['lastPushed']),
        lastPulled: _toInt(m['lastPulled']),
        userId: '${m['userId'] ?? 'local'}',
        hasSessionJwt: m['hasSessionJwt'] == true,
      );
}

class DiagnosticsSnapshot {
  const DiagnosticsSnapshot({
    this.appVersion = '0.2.0',
    this.sdkInt = 0,
    this.deviceModel = 'Unknown',
    this.cutoutType = 'Virtual',
    this.cutoutBounds = '0,0-0,0',
    this.logSizeBytes = 0,
    this.hasPendingCrash = false,
    this.crashReport = '',
    this.recentLogs = const [],
    this.permissions = const PermissionHealth(),
    this.sync = const SyncStatusData(),
    this.devConfig = const DeveloperConfigData(),
  });

  final String appVersion;
  final int sdkInt;
  final String deviceModel;
  final String cutoutType;
  final String cutoutBounds;
  final int logSizeBytes;
  final bool hasPendingCrash;
  final String crashReport;
  final List<String> recentLogs;
  final PermissionHealth permissions;
  final SyncStatusData sync;
  final DeveloperConfigData devConfig;

  String toSummaryText() {
    final buf = StringBuffer()
      ..writeln('App Version: $appVersion (SDK $sdkInt)')
      ..writeln('Device: $deviceModel')
      ..writeln('Cutout: $cutoutType bounds=$cutoutBounds')
      ..writeln(
        'Permissions: mic=${permissions.mic} notif=${permissions.notifications} overlay=${permissions.overlay} access=${permissions.accessibility} ime=${permissions.keyboard}',
      )
      ..writeln(
        'Config: supabase=${devConfig.isSupabaseConfigured} googleClient=${devConfig.googleWebClientId.isNotEmpty}',
      )
      ..writeln(
        'Sync: outbox=${sync.outboxCount} failed=${sync.failedCount} user=${sync.userId} lastError=${sync.lastError}',
      );
    return buf.toString().trim();
  }

  factory DiagnosticsSnapshot.fromMap(Map<Object?, Object?> m) =>
      DiagnosticsSnapshot(
        appVersion: '${m['appVersion'] ?? '0.2.0'}',
        sdkInt: _toInt(m['sdkInt']),
        deviceModel: '${m['deviceModel'] ?? 'Android'}',
        cutoutType: '${m['cutoutType'] ?? 'Virtual'}',
        cutoutBounds: '${m['cutoutBounds'] ?? '0,0-0,0'}',
        logSizeBytes: _toInt(m['logSizeBytes']),
        hasPendingCrash: m['hasPendingCrash'] == true,
        crashReport: '${m['crashReport'] ?? ''}',
        recentLogs: (m['recentLogs'] as List<Object?>? ?? const [])
            .map((e) => '$e')
            .toList(),
        permissions: m['permissions'] is Map<Object?, Object?>
            ? PermissionHealth.fromMap(m['permissions'] as Map<Object?, Object?>)
            : const PermissionHealth(),
        sync: m['sync'] is Map<Object?, Object?>
            ? SyncStatusData.fromMap(m['sync'] as Map<Object?, Object?>)
            : const SyncStatusData(),
        devConfig: m['devConfig'] is Map<Object?, Object?>
            ? DeveloperConfigData.fromMap(
                m['devConfig'] as Map<Object?, Object?>,
              )
            : const DeveloperConfigData(),
      );
}

class AppSnapshot {
  const AppSnapshot({
    this.notes = const [],
    this.tasks = const [],
    this.events = const [],
    this.expenses = const [],
    this.history = const [],
    this.reminders = const [],
    this.devices = const [],
    this.appPrefs = const AppPrefs(),
    this.permissions = const PermissionHealth(),
    this.sync = const SyncStatusData(),
    this.devConfig = const DeveloperConfigData(),
    this.hasPendingCrash = false,
    this.initialCommand = '',
  });

  final List<NoteItem> notes;
  final List<TaskItem> tasks;
  final List<CalendarEventItem> events;
  final List<ExpenseItem> expenses;
  final List<HistoryItem> history;
  final List<ReminderItem> reminders;
  final List<DeviceItem> devices;
  final AppPrefs appPrefs;
  final PermissionHealth permissions;
  final SyncStatusData sync;
  final DeveloperConfigData devConfig;
  final bool hasPendingCrash;
  final String initialCommand;

  factory AppSnapshot.fromMap(Map<Object?, Object?> m) {
    List<T> parseList<T>(String key, T Function(Map<Object?, Object?>) ctor) {
      final raw = m[key];
      if (raw is! List) return <T>[];
      return raw.whereType<Map<Object?, Object?>>().map(ctor).toList();
    }

    return AppSnapshot(
      notes: parseList('notes', NoteItem.fromMap),
      tasks: parseList('tasks', TaskItem.fromMap),
      events: parseList('events', CalendarEventItem.fromMap),
      expenses: parseList('expenses', ExpenseItem.fromMap),
      history: parseList('history', HistoryItem.fromMap),
      reminders: parseList('reminders', ReminderItem.fromMap),
      devices: parseList('devices', DeviceItem.fromMap),
      appPrefs: m['appPrefs'] is Map<Object?, Object?>
          ? AppPrefs.fromMap(m['appPrefs'] as Map<Object?, Object?>)
          : const AppPrefs(),
      permissions: m['permissions'] is Map<Object?, Object?>
          ? PermissionHealth.fromMap(m['permissions'] as Map<Object?, Object?>)
          : const PermissionHealth(),
      sync: m['sync'] is Map<Object?, Object?>
          ? SyncStatusData.fromMap(m['sync'] as Map<Object?, Object?>)
          : const SyncStatusData(),
      devConfig: m['devConfig'] is Map<Object?, Object?>
          ? DeveloperConfigData.fromMap(m['devConfig'] as Map<Object?, Object?>)
          : const DeveloperConfigData(),
      hasPendingCrash: m['hasPendingCrash'] == true,
      initialCommand: '${m['initialCommand'] ?? ''}',
    );
  }
}

class AgentCommandResult {
  const AgentCommandResult({required this.reply, this.pendingConfirm});
  final String reply;
  final String? pendingConfirm;
}

class SyncRunResult {
  const SyncRunResult({
    required this.pushed,
    required this.pulled,
    required this.failed,
    required this.outboxCount,
    this.error,
    this.syncedAtMs = 0,
  });

  final int pushed;
  final int pulled;
  final int failed;
  final int outboxCount;
  final String? error;
  final int syncedAtMs;
}

int _toInt(Object? v, {int fallback = 0}) {
  if (v is int) return v;
  if (v is num) return v.toInt();
  if (v is String) return int.tryParse(v) ?? fallback;
  return fallback;
}

double _toDouble(Object? v, {double fallback = 0.0}) {
  if (v is double) return v;
  if (v is num) return v.toDouble();
  if (v is String) return double.tryParse(v) ?? fallback;
  return fallback;
}
