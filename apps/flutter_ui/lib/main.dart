import 'package:material_ui/material_ui.dart';

import 'screens/monday_shell.dart';
import 'services/monday_bridge.dart';
import 'theme/coral_tokens.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(MondayFlutterApp(bridge: MethodChannelMondayBridge()));
}

class MondayFlutterApp extends StatelessWidget {
  const MondayFlutterApp({super.key, required this.bridge});
  final MondayBridge bridge;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'MONDAY',
      debugShowCheckedModeBanner: false,
      theme: CoralTokens.lightTheme(),
      darkTheme: CoralTokens.darkTheme(),
      themeMode: ThemeMode.dark,
      home: MondayShell(bridge: bridge),
    );
  }
}
