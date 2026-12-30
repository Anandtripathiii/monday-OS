import 'package:material_ui/material_ui.dart';

import '../../models/monday_models.dart';
import '../../theme/coral_tokens.dart';
import '../../widgets/coral_components.dart';
import '../../widgets/monday_orb.dart';

class AgentChatMessage {
  const AgentChatMessage({
    required this.isUser,
    required this.text,
    required this.timestampMs,
  });

  final bool isUser;
  final String text;
  final int timestampMs;
}

class AgentPage extends StatefulWidget {
  const AgentPage({
    super.key,
    required this.initialCommand,
    required this.messages,
    required this.orbState,
    required this.pendingConfirm,
    required this.overlayGranted,
    required this.privateMode,
    required this.onSend,
    required this.onConfirm,
    required this.onCancel,
    required this.onStartOverlay,
    required this.onOpenOverlaySettings,
  });

  final String initialCommand;
  final List<AgentChatMessage> messages;
  final OrbVisualState orbState;
  final String? pendingConfirm;
  final bool overlayGranted;
  final bool privateMode;
  final void Function(String command) onSend;
  final VoidCallback onConfirm;
  final VoidCallback onCancel;
  final VoidCallback onStartOverlay;
  final VoidCallback onOpenOverlaySettings;

  @override
  State<AgentPage> createState() => _AgentPageState();
}

class _AgentPageState extends State<AgentPage> {
  late final TextEditingController _ctrl;
  final _scrollCtrl = ScrollController();

  static const List<String> _suggestions = [
    'Check battery',
    'Flashlight on',
    'Flashlight off',
    'Open Chrome',
    'Set alarm 7 AM',
    'Lock my PC',
  ];

  @override
  void initState() {
    super.initState();
    _ctrl = TextEditingController(text: widget.initialCommand);
  }

  @override
  void didUpdateWidget(covariant AgentPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.messages.length != oldWidget.messages.length) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_scrollCtrl.hasClients) {
          _scrollCtrl.animateTo(
            _scrollCtrl.position.maxScrollExtent,
            duration: const Duration(milliseconds: 220),
            curve: Curves.easeOut,
          );
        }
      });
    }
  }

  @override
  void dispose() {
    _ctrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  void _submit([String? preset]) {
    final txt = (preset ?? _ctrl.text).trim();
    if (txt.isEmpty) return;
    if (preset == null) _ctrl.clear();
    widget.onSend(txt);
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Column(
      children: [
        // Compact Orb Header
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
          child: Row(
            children: [
              MondayOrb(state: widget.orbState, size: 58),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      widget.pendingConfirm != null
                          ? 'Awaiting confirmation'
                          : 'MONDAY Assistant',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.w600,
                          ),
                    ),
                    const SizedBox(height: 4),
                    Wrap(
                      spacing: 6,
                      children: [
                        StatusPill(
                          label: widget.overlayGranted
                              ? 'Overlay Ready'
                              : 'Overlay Off',
                          ok: widget.overlayGranted,
                          warn: !widget.overlayGranted,
                        ),
                        if (widget.privateMode)
                          const StatusPill(
                            label: 'No History',
                            ok: false,
                            warn: true,
                          ),
                      ],
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: 'Dynamic Island & Bubble',
                onPressed: widget.overlayGranted
                    ? widget.onStartOverlay
                    : widget.onOpenOverlaySettings,
                icon: Icon(
                  Icons.layers_outlined,
                  color: widget.overlayGranted
                      ? CoralTokens.coralRed
                      : cs.onSurfaceVariant,
                ),
              ),
            ],
          ),
        ),

        // Quick suggestions strip
        SizedBox(
          height: 42,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            itemCount: _suggestions.length,
            separatorBuilder: (_, _) => const SizedBox(width: 8),
            itemBuilder: (ctx, i) => ActionChip(
              label: Text(_suggestions[i], style: const TextStyle(fontSize: 12)),
              onPressed: () => _submit(_suggestions[i]),
            ),
          ),
        ),
        const SizedBox(height: 8),

        // Chat Transcript
        Expanded(
          child: ListView.builder(
            controller: _scrollCtrl,
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            itemCount: widget.messages.length,
            itemBuilder: (ctx, i) {
              final msg = widget.messages[i];
              return Align(
                alignment:
                    msg.isUser ? Alignment.centerRight : Alignment.centerLeft,
                child: Container(
                  constraints: const BoxConstraints(maxWidth: 320),
                  margin: const EdgeInsets.only(bottom: 10),
                  padding: const EdgeInsets.symmetric(
                    horizontal: 14,
                    vertical: 10,
                  ),
                  decoration: BoxDecoration(
                    color: msg.isUser
                        ? CoralTokens.coralRed
                        : Theme.of(context).colorScheme.surface,
                    borderRadius: BorderRadius.circular(14),
                    border: msg.isUser
                        ? null
                        : Border.all(
                            color: Theme.of(context).colorScheme.outline,
                          ),
                  ),
                  child: Text(
                    msg.text,
                    style: TextStyle(
                      color: msg.isUser
                          ? Colors.white
                          : Theme.of(context).colorScheme.onSurface,
                      fontSize: 14,
                    ),
                  ),
                ),
              );
            },
          ),
        ),

        // Risk Confirmation Bar
        if (widget.pendingConfirm != null)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: Card(
              color: CoralTokens.coralSoft,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Confirm action: ${widget.pendingConfirm}',
                      style: const TextStyle(fontWeight: FontWeight.w600),
                    ),
                    const SizedBox(height: 10),
                    Row(
                      children: [
                        FilledButton(
                          onPressed: widget.onConfirm,
                          child: const Text('Confirm'),
                        ),
                        const SizedBox(width: 8),
                        OutlinedButton(
                          onPressed: widget.onCancel,
                          child: const Text('Cancel'),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ),

        // Input Composer
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 12),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _ctrl,
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => _submit(),
                    decoration: const InputDecoration(
                      hintText: 'Ask MONDAY or control phone/PC...',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton.filled(
                  style: IconButton.styleFrom(
                    backgroundColor: CoralTokens.coralRed,
                    foregroundColor: Colors.white,
                    padding: const EdgeInsets.all(12),
                  ),
                  onPressed: () => _submit(),
                  icon: const Icon(Icons.send_rounded, size: 20),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
