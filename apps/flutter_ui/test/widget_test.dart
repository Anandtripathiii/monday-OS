import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:monday_flutter_ui/main.dart';
import 'package:monday_flutter_ui/models/monday_models.dart';
import 'package:monday_flutter_ui/services/monday_bridge.dart';
import 'package:monday_flutter_ui/utils/dictation_pipeline.dart';

class _FakeBridge implements MondayBridge {
  _FakeBridge({this.hasPendingCrash = false});

  bool hasPendingCrash;
  bool logsCleared = false;
  bool outboxCleared = false;
  DeveloperConfigData config = const DeveloperConfigData();
  AppPrefs prefs = const AppPrefs(userName: 'Anand');
  SyncStatusData sync = const SyncStatusData(
    outboxCount: 2,
    failedCount: 1,
    lastError: 'HTTP 401: sign in required',
    userId: 'local',
  );
  List<String> logs = [
    '2026-12-30 12:00:00 [SYNC] Outbox retry scheduled',
    '2026-12-30 12:01:00 [CONFIG] Loaded encrypted config',
  ];

  @override
  Future<AppSnapshot> getSnapshot() async => AppSnapshot(
        notes: const [
          NoteItem(
            id: 'n1',
            title: 'Encrypted Note',
            content: 'Secret body',
            updatedAt: 1000,
          ),
        ],
        tasks: const [
          TaskItem(id: 't1', title: 'Ship Flutter UI', status: 'todo'),
        ],
        history: const [
          HistoryItem(
            id: 'h1',
            mode: 'agent',
            title: 'Check battery',
            subtitle: 'Battery is at 82%.',
          ),
        ],
        reminders: const [
          ReminderItem(id: 'r1', title: 'Push Flutter commits'),
        ],
        devices: const [
          DeviceItem(
            id: 'phone',
            name: 'Pixel Test',
            platform: 'android',
            isCurrent: true,
          ),
        ],
        appPrefs: prefs,
        sync: sync,
        devConfig: config,
        hasPendingCrash: hasPendingCrash,
      );

  @override
  Future<DiagnosticsSnapshot> getDiagnostics() async => DiagnosticsSnapshot(
        appVersion: '0.2.0',
        sdkInt: 35,
        deviceModel: 'Pixel Test',
        cutoutType: 'Hardware',
        cutoutBounds: '400,0-520,80',
        logSizeBytes: 1280,
        hasPendingCrash: hasPendingCrash,
        crashReport: hasPendingCrash ? 'NullPointerException in test' : '',
        recentLogs: logs,
        sync: sync,
        devConfig: config,
      );

  @override
  Future<void> clearLogs() async {
    logsCleared = true;
    logs = [];
  }

  @override
  Future<void> clearOutbox() async {
    outboxCleared = true;
    sync = const SyncStatusData();
  }

  @override
  Future<void> dismissCrash() async => hasPendingCrash = false;

  @override
  Future<void> saveDeveloperConfig({
    required String supabaseUrl,
    required String supabaseAnonKey,
    required String googleWebClientId,
  }) async {
    config = DeveloperConfigData(
      supabaseUrl: supabaseUrl,
      supabaseAnonKey: supabaseAnonKey,
      googleWebClientId: googleWebClientId,
      maskedAnonKey: supabaseAnonKey.isEmpty ? '' : 'anon••••1234',
    );
  }

  @override
  Future<void> clearDeveloperConfig() async =>
      config = const DeveloperConfigData();

  @override
  Future<String> testSupabase({
    required String supabaseUrl,
    required String supabaseAnonKey,
  }) async =>
      'Supabase connected (HTTP 200) · RLS active on notes (HTTP 401, sign in required).';

  @override
  Future<String> testGoogleSignIn(String googleWebClientId) async =>
      'Google Sign-In OK: test@example.com';

  @override
  Future<SyncRunResult> syncNow({bool forceRetry = false}) async =>
      const SyncRunResult(
        pushed: 0,
        pulled: 0,
        failed: 1,
        outboxCount: 2,
        error: 'HTTP 401: sign in required',
      );

  @override
  Future<String> exportPairingQr() async =>
      '{"app":"MONDAY","v":1,"user_id":"local","device_id":"phone","key":"abc"}';

  @override
  Future<String> importPairingQr(String qrJson) async =>
      'Imported 256-bit E2E data key securely into Android Keystore.';

  @override
  Future<void> saveAppPrefs({
    String? userName,
    String? themeMode,
    bool? privateMode,
    String? currencySymbol,
    String? dictationLevel,
    String? dictationLang,
  }) async {
    prefs = prefs.copyWith(
      userName: userName,
      themeMode: themeMode,
      privateMode: privateMode,
      currencySymbol: currencySymbol,
      dictationLevel: dictationLevel,
      dictationLang: dictationLang,
    );
  }

  @override
  Future<void> saveHistory({
    required String mode,
    required String title,
    String subtitle = '',
    String rawText = '',
    String cleanedText = '',
    String finalText = '',
    String appName = 'MONDAY Phone',
  }) async {}

  @override
  Future<void> updateHistory({
    required String id,
    bool? deleted,
    bool? flaggedWrong,
  }) async {}

  @override
  Future<void> saveReminder({
    required String title,
    int triggerAtMillis = 0,
    bool completed = false,
    String? id,
    bool deleted = false,
  }) async {}

  @override
  Future<String> confirmAgentCommand(String command) async => 'Confirmed.';

  @override
  Future<void> openSystemSettings(String target) async {}

  @override
  Future<void> requestMicAndNotif() async {}

  @override
  Future<void> saveEvent({
    required String title,
    required String startAtIso,
    String? endAtIso,
    String source = 'local',
    String? id,
    bool deleted = false,
  }) async {}

  @override
  Future<void> saveExpense({
    required String title,
    required double amount,
    String category = 'General',
    String spentAtIso = 'Today',
    String? id,
    bool deleted = false,
  }) async {}

  @override
  Future<void> saveNote({
    required String title,
    required String content,
    String? id,
    bool deleted = false,
  }) async {}

  @override
  Future<void> saveTask({
    required String title,
    String status = 'todo',
    String priority = 'medium',
    String dueAt = '',
    String? id,
    bool deleted = false,
  }) async {}

  @override
  Future<AgentCommandResult> sendAgentCommand(String command) async =>
      AgentCommandResult(reply: 'Got it: "$command".');

  @override
  Future<void> shareLogs(String summary) async {}

  @override
  Future<String> startOverlay() async => 'Overlay active.';
}

void main() {
  test('DictationPipeline matches shared core_cases.json', () {
    final c1 = DictationPipeline.process(
      'umm Tuesday, sorry, Friday send my link pls',
      level: 'light',
      appCategory: 'chat',
    );
    expect(c1.cleaned, 'Friday send my link pls');
    expect(c1.formatted, 'Friday send my link pls.');

    final c2 = DictationPipeline.process(
      'yaar kal nahi, parso 3 baje meeting rakhna',
      level: 'light',
      appCategory: 'chat',
    );
    expect(c2.cleaned, 'parso 3 baje meeting rakhna');
    expect(c2.formatted, 'Parso 3 baje meeting rakhna.');

    final c3 = DictationPipeline.process(
      'buy milk new line call mom new line pay rent',
      level: 'light',
      appCategory: 'notes',
    );
    expect(c3.formatted, 'Buy milk\nCall mom\nPay rent.');

    final c4 = DictationPipeline.process(
      'snake case user auth token',
      level: 'light',
      appCategory: 'code',
    );
    expect(c4.formatted, 'user_auth_token');
  });

  testWidgets('Full app navigation at phone size (390x844): Dashboard, Apps, Sync, Settings, Diagnostics',
      (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    final bridge = _FakeBridge();
    await tester.pumpWidget(MondayFlutterApp(bridge: bridge));
    await tester.pumpAndSettle();

    // Starts on Dashboard with greeting & live sync pill
    expect(find.textContaining('Anand'), findsOneWidget);
    expect(find.text('Sync (2)'), findsWidgets);

    // Open Apps catalog (21 connectors with real desktop PNG marks)
    await tester.tap(find.text('Apps'));
    await tester.pumpAndSettle();
    expect(find.text('Google Calendar'), findsOneWidget);

    // Open desktop Sidebar Drawer via More -> Devices & Sync
    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Devices & Sync'),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.text('Devices & Sync'));
    await tester.pumpAndSettle();
    expect(find.text('E2E Sync Queue'), findsOneWidget);
    expect(find.text('HTTP 401: sign in required'), findsOneWidget);

    // Jump to Settings > Developer (verify theme mini-previews)
    await tester.scrollUntilVisible(
      find.text('Configure Supabase'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Configure Supabase'));
    await tester.pumpAndSettle();
    expect(find.text('General & Appearance'), findsOneWidget);
    expect(find.text('Dark'), findsOneWidget);
    expect(find.text('Light'), findsOneWidget);
    expect(find.text('Auto'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.widgetWithText(TextField, 'Supabase URL'),
      250,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    await tester.enterText(
      find.widgetWithText(TextField, 'Supabase URL'),
      'https://demo.supabase.co',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Supabase Anon Key'),
      'anon-key-1234',
    );
    await tester.scrollUntilVisible(
      find.text('Test Supabase'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Test Supabase'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Supabase connected (HTTP 200)'), findsOneWidget);

    // Navigate to Diagnostics via Drawer
    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Diagnostics'),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.text('Diagnostics'));
    await tester.pumpAndSettle();
    expect(find.text('System & Sync Summary'), findsOneWidget);
    expect(find.textContaining('Pixel Test'), findsOneWidget);
  });

  testWidgets('Wide layout displays persistent desktop MondaySidebar rail',
      (tester) async {
    tester.view.physicalSize = const Size(960, 720);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(MondayFlutterApp(bridge: _FakeBridge()));
    await tester.pumpAndSettle();

    expect(find.text('MONDAY'), findsOneWidget);
    expect(find.text('Anand'), findsOneWidget);
    expect(find.textContaining('Good '), findsOneWidget);
  });

  testWidgets('Crash recovery gate renders and dismisses cleanly',
      (tester) async {
    final bridge = _FakeBridge(hasPendingCrash: true);
    await tester.pumpWidget(MondayFlutterApp(bridge: bridge));
    await tester.pumpAndSettle();

    expect(find.text('MONDAY recovered from an unexpected error'), findsOneWidget);
    await tester.tap(find.text('Continue'));
    await tester.pumpAndSettle();

    expect(bridge.hasPendingCrash, isFalse);
    expect(find.text('MONDAY recovered from an unexpected error'), findsNothing);
  });
}
