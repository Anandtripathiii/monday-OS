import 'package:material_ui/material_ui.dart';

import 'screens/monday_shell.dart';
import 'services/monday_bridge.dart';
import 'theme/coral_tokens.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(MondayFlutterApp(bridge: MethodChannelMondayBridge()));
}

class MondayFlutterApp extends StatefulWidget {
  const MondayFlutterApp({super.key, required this.bridge});
  final MondayBridge bridge;

  @override
  State<MondayFlutterApp> createState() => _MondayFlutterAppState();
}

class _MondayFlutterAppState extends State<MondayFlutterApp> {
  ThemeMode _themeMode = ThemeMode.dark;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'MONDAY',
      debugShowCheckedModeBanner: false,
      theme: CoralTokens.lightTheme(),
      darkTheme: CoralTokens.darkTheme(),
      themeMode: _themeMode,
      home: MondayShell(
        bridge: widget.bridge,
        onThemeModeChanged: (mode) {
          if (_themeMode != mode) {
            setState(() => _themeMode = mode);
          }
        },
      ),
    );
  }
}
