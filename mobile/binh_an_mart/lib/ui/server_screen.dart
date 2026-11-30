import 'package:flutter/material.dart';

import '../api_client.dart';
import 'common.dart';

class ServerScreen extends StatefulWidget {
  const ServerScreen({
    super.key,
    this.current,
    required this.onCheck,
    required this.onSave,
  });

  final Uri? current;
  final Future<void> Function(Uri) onCheck;
  final Future<void> Function(Uri) onSave;

  @override
  State<ServerScreen> createState() => _ServerScreenState();
}

class _ServerScreenState extends State<ServerScreen> {
  final _form = GlobalKey<FormState>();
  late final _address = TextEditingController(
    text: widget.current?.toString() ?? defaultServerAddress,
  );
  bool _checking = false;
  bool _saving = false;
  String? _message;
  bool _error = false;

  @override
  void dispose() {
    _address.dispose();
    super.dispose();
  }

  Future<void> _run({required bool save}) async {
    if (_checking || _saving || !_form.currentState!.validate()) return;
    final server = parseServerAddress(_address.text)!;
    FocusScope.of(context).unfocus();
    setState(() {
      _checking = !save;
      _saving = save;
      _error = false;
      _message = !save && server.scheme == 'https' ? serverStarting : null;
    });
    try {
      if (save) {
        await widget.onSave(server);
        if (mounted && widget.current != null) Navigator.of(context).pop();
      } else {
        await widget.onCheck(server);
        if (mounted) {
          setState(() {
            _error = false;
            _message = 'Đã kết nối. Máy chủ sẵn sàng.';
          });
        }
      }
    } on ApiException catch (error) {
      if (mounted) {
        setState(() {
          _error = true;
          _message = error.message;
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _checking = false;
          _saving = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: !_saving,
      child: Scaffold(
        appBar: AppBar(title: const Text('Cài đặt máy chủ')),
        body: SafeArea(
          top: false,
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(24),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Form(
                  key: _form,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Icon(
                        Icons.public,
                        size: 52,
                        color: theme.colorScheme.primary,
                      ),
                      const SizedBox(height: 16),
                      Text(
                        'Kết nối Bình An Mart',
                        textAlign: TextAlign.center,
                        style: theme.textTheme.headlineSmall?.copyWith(
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 10),
                      const Text(
                        'Máy chủ công khai mặc định là $defaultServerAddress. '
                        'Khi trình diễn trên mạng nội bộ, bạn có thể dùng địa chỉ như http://192.168.1.10:8000.',
                      ),
                      const SizedBox(height: 22),
                      TextFormField(
                        controller: _address,
                        enabled: !_checking && !_saving,
                        autocorrect: false,
                        enableSuggestions: false,
                        keyboardType: TextInputType.url,
                        decoration: const InputDecoration(
                          labelText: 'Địa chỉ máy chủ',
                          hintText: defaultServerAddress,
                          prefixIcon: Icon(Icons.link),
                        ),
                        validator: (value) =>
                            parseServerAddress(value ?? '') == null
                            ? 'Nhập địa chỉ máy chủ bắt đầu bằng https:// hoặc http://.'
                            : null,
                        onChanged: (_) {
                          if (_message != null) setState(() => _message = null);
                        },
                      ),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton(
                          onPressed: _checking || _saving
                              ? null
                              : () => setState(() {
                                  _address.text = defaultServerAddress;
                                  _form.currentState!.validate();
                                  _message = null;
                                }),
                          child: const Text('Dùng máy chủ mặc định'),
                        ),
                      ),
                      if (_message case final message?) ...[
                        const SizedBox(height: 16),
                        Semantics(
                          liveRegion: true,
                          child: MessagePanel(message, error: _error),
                        ),
                      ],
                      const SizedBox(height: 20),
                      OutlinedButton.icon(
                        onPressed: _checking || _saving
                            ? null
                            : () => _run(save: false),
                        icon: const Icon(Icons.network_ping),
                        label: Text(
                          _checking ? 'Đang kiểm tra…' : 'Kiểm tra kết nối',
                        ),
                      ),
                      const SizedBox(height: 8),
                      FilledButton(
                        onPressed: _checking || _saving
                            ? null
                            : () => _run(save: true),
                        child: Text(_saving ? 'Đang lưu…' : 'Lưu địa chỉ'),
                      ),
                      if (widget.current != null) ...[
                        const SizedBox(height: 12),
                        const Text(
                          'Khi đổi địa chỉ máy chủ, bạn sẽ cần đăng nhập lại.',
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
