import 'package:flutter/services.dart';

import '../models/monday_models.dart';

/// Platform channel bridge to Kotlin native services (`Room`, `SyncEngine`,
/// `SecureConfigStore`, `DiagnosticsLogStore`, `AndroidAgentRouter`, overlays).
abstract class MondayBridge {
  Future<AppSnapshot> getSnapshot();
  Future<void> saveNote({
    required String title,
    required String content,
    String? id,
    bool deleted = false,
  });
  Future<void> saveTask({
    required String title,
    String status = 'todo',
    String priority = 'medium',
    String dueAt = '',
    String? id,
    bool deleted = false,
  });
  Future<void> saveReminder({
    required String title,
    int triggerAtMillis = 0,
    bool completed = false,
    String? id,
    bool deleted = false,
  });
  Future<void> saveEvent({
    required String title,
    required String startAtIso,
    String? endAtIso,
    String source = 'local',
    String? id,
    bool deleted = false,
  });
  Future<void> saveExpense({
    required String title,
    required double amount,
    String category = 'General',
    String spentAtIso = 'Today',
    String? id,
    bool deleted = false,
  });
  Future<void> saveHistory({
    required String mode,
    required String title,
    String subtitle = '',
    String rawText = '',
    String cleanedText = '',
    String finalText = '',
    String appName = 'MONDAY Phone',
  });
  Future<void> updateHistory({
    required String id,
    bool? deleted,
    bool? flaggedWrong,
  });
  Future<void> saveAppPrefs({
    String? userName,
    String? themeMode,
    bool? privateMode,
    String? currencySymbol,
    String? dictationLevel,
    String? dictationLang,
  });
  Future<String> exportPairingQr();
  Future<String> importPairingQr(String qrJson);
  Future<AgentCommandResult> sendAgentCommand(String command);
  Future<String> confirmAgentCommand(String command);
  Future<SyncRunResult> syncNow({bool forceRetry = false});
  Future<void> clearOutbox();
  Future<void> saveDeveloperConfig({
    required String supabaseUrl,
    required String supabaseAnonKey,
    required String googleWebClientId,
  });
  Future<void> clearDeveloperConfig();
  Future<String> testSupabase({
    required String supabaseUrl,
    required String supabaseAnonKey,
  });
  Future<String> testGoogleSignIn(String googleWebClientId);
  Future<void> requestMicAndNotif();
  Future<void> openSystemSettings(String target);
  Future<String> startOverlay();
  Future<DiagnosticsSnapshot> getDiagnostics();
  Future<void> shareLogs(String summary);
  Future<void> clearLogs();
  Future<void> dismissCrash();
}

class MethodChannelMondayBridge implements MondayBridge {
  MethodChannelMondayBridge({MethodChannel? channel})
      : _channel = channel ?? const MethodChannel('ai.monday.assistant/bridge');

  final MethodChannel _channel;

  Future<Map<Object?, Object?>> _invokeMap(
    String method, [
    Map<String, Object?>? args,
  ]) async {
    final res = await _channel.invokeMethod<Map<Object?, Object?>>(method, args);
    return res ?? const {};
  }

  @override
  Future<AppSnapshot> getSnapshot() async =>
      AppSnapshot.fromMap(await _invokeMap('getSnapshot'));

  @override
  Future<void> saveNote({
    required String title,
    required String content,
    String? id,
    bool deleted = false,
  }) =>
      _channel.invokeMethod('saveNote', {
        'id': id,
        'title': title,
        'content': content,
        'deleted': deleted,
      });

  @override
  Future<void> saveTask({
    required String title,
    String status = 'todo',
    String priority = 'medium',
    String dueAt = '',
    String? id,
    bool deleted = false,
  }) =>
      _channel.invokeMethod('saveTask', {
        'id': id,
        'title': title,
        'status': status,
        'priority': priority,
        'dueAt': dueAt,
        'deleted': deleted,
      });

  @override
  Future<void> saveReminder({
    required String title,
    int triggerAtMillis = 0,
    bool completed = false,
    String? id,
    bool deleted = false,
  }) =>
      _channel.invokeMethod('saveReminder', {
        'id': id,
        'title': title,
        'triggerAtMillis': triggerAtMillis,
        'completed': completed,
        'deleted': deleted,
      });

  @override
  Future<void> saveEvent({
    required String title,
    required String startAtIso,
    String? endAtIso,
    String source = 'local',
    String? id,
    bool deleted = false,
  }) =>
      _channel.invokeMethod('saveEvent', {
        'id': id,
        'title': title,
        'startAtIso': startAtIso,
        'endAtIso': endAtIso ?? startAtIso,
        'source': source,
        'deleted': deleted,
      });

  @override
  Future<void> saveExpense({
    required String title,
    required double amount,
    String category = 'General',
    String spentAtIso = 'Today',
    String? id,
    bool deleted = false,
  }) =>
      _channel.invokeMethod('saveExpense', {
        'id': id,
        'title': title,
        'amount': amount,
        'category': category,
        'spentAtIso': spentAtIso,
        'deleted': deleted,
      });

  @override
  Future<void> saveHistory({
    required String mode,
    required String title,
    String subtitle = '',
    String rawText = '',
    String cleanedText = '',
    String finalText = '',
    String appName = 'MONDAY Phone',
  }) =>
      _channel.invokeMethod('saveHistory', {
        'mode': mode,
        'title': title,
        'subtitle': subtitle,
        'rawText': rawText,
        'cleanedText': cleanedText,
        'finalText': finalText,
        'appName': appName,
      });

  @override
  Future<void> updateHistory({
    required String id,
    bool? deleted,
    bool? flaggedWrong,
  }) =>
      _channel.invokeMethod('updateHistory', {
        'id': id,
        'deleted': deleted,
        'flaggedWrong': flaggedWrong,
      });

  @override
  Future<void> saveAppPrefs({
    String? userName,
    String? themeMode,
    bool? privateMode,
    String? currencySymbol,
    String? dictationLevel,
    String? dictationLang,
  }) =>
      _channel.invokeMethod('saveAppPrefs', {
        'userName': userName,
        'themeMode': themeMode,
        'privateMode': privateMode,
        'currencySymbol': currencySymbol,
        'dictationLevel': dictationLevel,
        'dictationLang': dictationLang,
      });

  @override
  Future<String> exportPairingQr() async =>
      await _channel.invokeMethod<String>('exportPairingQr') ?? '';

  @override
  Future<String> importPairingQr(String qrJson) async =>
      await _channel.invokeMethod<String>(
        'importPairingQr',
        {'qrJson': qrJson},
      ) ??
      'Imported E2E data key.';

  @override
  Future<AgentCommandResult> sendAgentCommand(String command) async {
    final map = await _invokeMap('sendAgentCommand', {'command': command});
    final confirm = map['pendingConfirm']?.toString();
    return AgentCommandResult(
      reply: '${map['reply'] ?? 'Done.'}',
      pendingConfirm: (confirm == null || confirm.isEmpty) ? null : confirm,
    );
  }

  @override
  Future<String> confirmAgentCommand(String command) async =>
      await _channel.invokeMethod<String>(
        'confirmAgentCommand',
        {'command': command},
      ) ??
      'Confirmed.';

  @override
  Future<SyncRunResult> syncNow({bool forceRetry = false}) async {
    final map = await _invokeMap('syncNow', {'forceRetry': forceRetry});
    final err = map['error']?.toString();
    return SyncRunResult(
      pushed: (map['pushed'] as num?)?.toInt() ?? 0,
      pulled: (map['pulled'] as num?)?.toInt() ?? 0,
      failed: (map['failed'] as num?)?.toInt() ?? 0,
      outboxCount: (map['outboxCount'] as num?)?.toInt() ?? 0,
      error: (err == null || err.isEmpty || err == 'None') ? null : err,
      syncedAtMs: (map['syncedAtMs'] as num?)?.toInt() ?? 0,
    );
  }

  @override
  Future<void> clearOutbox() => _channel.invokeMethod('clearOutbox');

  @override
  Future<void> saveDeveloperConfig({
    required String supabaseUrl,
    required String supabaseAnonKey,
    required String googleWebClientId,
  }) =>
      _channel.invokeMethod('saveDeveloperConfig', {
        'supabaseUrl': supabaseUrl,
        'supabaseAnonKey': supabaseAnonKey,
        'googleWebClientId': googleWebClientId,
      });

  @override
  Future<void> clearDeveloperConfig() =>
      _channel.invokeMethod('clearDeveloperConfig');

  @override
  Future<String> testSupabase({
    required String supabaseUrl,
    required String supabaseAnonKey,
  }) async =>
      await _channel.invokeMethod<String>('testSupabase', {
        'supabaseUrl': supabaseUrl,
        'supabaseAnonKey': supabaseAnonKey,
      }) ??
      'Supabase test finished.';

  @override
  Future<String> testGoogleSignIn(String googleWebClientId) async =>
      await _channel.invokeMethod<String>(
        'testGoogleSignIn',
        {'googleWebClientId': googleWebClientId},
      ) ??
      'Google Sign-In test finished.';

  @override
  Future<void> requestMicAndNotif() =>
      _channel.invokeMethod('requestMicAndNotif');

  @override
  Future<void> openSystemSettings(String target) =>
      _channel.invokeMethod('openSystemSettings', {'target': target});

  @override
  Future<String> startOverlay() async =>
      await _channel.invokeMethod<String>('startOverlay') ??
      'Overlay requested.';

  @override
  Future<DiagnosticsSnapshot> getDiagnostics() async =>
      DiagnosticsSnapshot.fromMap(await _invokeMap('getDiagnostics'));

  @override
  Future<void> shareLogs(String summary) =>
      _channel.invokeMethod('shareLogs', {'summary': summary});

  @override
  Future<void> clearLogs() => _channel.invokeMethod('clearLogs');

  @override
  Future<void> dismissCrash() => _channel.invokeMethod('dismissCrash');
}
