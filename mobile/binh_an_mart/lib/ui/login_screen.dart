import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api_client.dart';
import 'common.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({
    super.key,
    required this.onLogin,
    required this.onSettings,
    required this.server,
    this.notice,
    this.onRegister,
    this.onOtp,
  });

  final Future<void> Function(String email, String password) onLogin;
  final Future<void> Function(String token, String code)? onOtp;
  final VoidCallback onSettings;
  final Uri server;
  final VoidCallback? onRegister;
  final String? notice;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _password = TextEditingController();
  final _code = TextEditingController();
  String? _otpToken;
  bool _hidden = true;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    _code.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final token = _otpToken;
      if (token == null) {
        await widget.onLogin(_email.text.trim(), _password.text);
      } else {
        await widget.onOtp!(token, _code.text);
      }
    } on OtpRequired catch (challenge) {
      if (mounted) {
        _password.clear();
        setState(() {
          _otpToken = widget.onOtp == null ? null : challenge.token;
          _error = widget.onOtp == null
              ? 'Tài khoản yêu cầu mã xác thực.'
              : null;
        });
      }
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        appBar: AppBar(
          actions: [
            IconButton(
              tooltip: 'Cài đặt máy chủ',
              onPressed: _busy ? null : widget.onSettings,
              icon: const Icon(Icons.settings_outlined),
            ),
            const SizedBox(width: 8),
          ],
        ),
        body: SafeArea(
          top: false,
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.fromLTRB(24, 12, 24, 32),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: AutofillGroup(
                  child: Form(
                    key: _form,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Align(
                          alignment: Alignment.centerLeft,
                          child: DecoratedBox(
                            decoration: BoxDecoration(
                              color: theme.colorScheme.primaryContainer,
                              borderRadius: BorderRadius.circular(22),
                            ),
                            child: Padding(
                              padding: const EdgeInsets.all(17),
                              child: Icon(
                                Icons.verified_user_outlined,
                                size: 36,
                                color: theme.colorScheme.onPrimaryContainer,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 22),
                        Text(
                          'Bình An Mart',
                          style: theme.textTheme.headlineLarge?.copyWith(
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Đăng nhập để tiếp tục',
                          style: theme.textTheme.bodyLarge,
                        ),
                        const SizedBox(height: 24),
                        if (_error ?? widget.notice case final message?) ...[
                          MessagePanel(message, error: _error != null),
                          const SizedBox(height: 16),
                        ],
                        if (_otpToken == null) ...[
                          TextFormField(
                            controller: _email,
                            enabled: !_busy,
                            decoration: const InputDecoration(
                              labelText: 'Email',
                              prefixIcon: Icon(Icons.mail_outline),
                            ),
                            keyboardType: TextInputType.emailAddress,
                            textInputAction: TextInputAction.next,
                            autofillHints: const [AutofillHints.username],
                            autocorrect: false,
                            validator: (value) =>
                                RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
                                    .hasMatch(value?.trim() ?? '')
                                ? null
                                : 'Vui lòng nhập email hợp lệ.',
                          ),
                          const SizedBox(height: 14),
                          TextFormField(
                            controller: _password,
                            enabled: !_busy,
                            obscureText: _hidden,
                            decoration: InputDecoration(
                              labelText: 'Mật khẩu',
                              prefixIcon: const Icon(Icons.lock_outline),
                              suffixIcon: IconButton(
                                tooltip: _hidden
                                    ? 'Hiện mật khẩu'
                                    : 'Ẩn mật khẩu',
                                onPressed: () =>
                                    setState(() => _hidden = !_hidden),
                                icon: Icon(
                                  _hidden
                                      ? Icons.visibility_outlined
                                      : Icons.visibility_off_outlined,
                                ),
                              ),
                            ),
                            textInputAction: TextInputAction.done,
                            autofillHints: const [AutofillHints.password],
                            enableSuggestions: false,
                            autocorrect: false,
                            onFieldSubmitted: (_) => _submit(),
                            validator: (value) => (value?.isEmpty ?? true)
                                ? 'Vui lòng nhập mật khẩu.'
                                : null,
                          ),
                        ] else
                          TextFormField(
                            controller: _code,
                            enabled: !_busy,
                            autofocus: true,
                            autofillHints: const [AutofillHints.oneTimeCode],
                            inputFormatters: [
                              FilteringTextInputFormatter.digitsOnly,
                            ],
                            keyboardType: TextInputType.number,
                            maxLength: 6,
                            decoration: const InputDecoration(
                              labelText: 'Mã xác thực 6 chữ số',
                            ),
                            validator: (value) => value?.length == 6
                                ? null
                                : 'Vui lòng nhập đủ 6 chữ số.',
                            onFieldSubmitted: (_) => _submit(),
                          ),
                        const SizedBox(height: 22),
                        FilledButton(
                          onPressed: _busy ? null : _submit,
                          child: Text(
                            _busy
                                ? 'Đang đăng nhập…'
                                : _otpToken == null
                                ? 'Đăng nhập'
                                : 'Xác thực mã OTP',
                          ),
                        ),
                        if (_otpToken != null)
                          TextButton(
                            onPressed: _busy
                                ? null
                                : () => setState(() {
                                    _otpToken = null;
                                    _error = null;
                                    _code.clear();
                                  }),
                            child: const Text('Quay lại đăng nhập'),
                          )
                        else if (widget.onRegister != null)
                          TextButton(
                            onPressed: _busy ? null : widget.onRegister,
                            child: const Text('Đăng ký tài khoản người mua'),
                          ),
                        const SizedBox(height: 20),
                        Text(
                          'Máy chủ · ${widget.server.authority}',
                          style: theme.textTheme.bodySmall,
                          textAlign: TextAlign.center,
                        ),
                      ],
                    ),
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
