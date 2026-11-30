import 'package:flutter/material.dart';

import '../market_models.dart';
import '../market_scope.dart';
import 'buyer_orders.dart';
import 'catalog.dart';
import 'market_widgets.dart';

class BuyerShell extends StatefulWidget {
  const BuyerShell({super.key});

  @override
  State<BuyerShell> createState() => _BuyerShellState();
}

class _BuyerShellState extends State<BuyerShell> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final titles = ['Bình An Mart', 'Danh mục', 'Thông báo', 'Tôi'];
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            if (_tab == 0) ...[
              const Icon(Icons.verified_user_outlined, size: 22, color: forest),
              const SizedBox(width: 7),
            ],
            Text(titles[_tab]),
          ],
        ),
        actions: const [CartAction(), SizedBox(width: 5)],
      ),
      body: SafeArea(
        top: false,
        bottom: false,
        child: Column(
          children: [
            if (_tab == 0)
              Padding(
                padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
                child: SizedBox(
                  width: double.infinity,
                  height: 47,
                  child: OutlinedButton(
                    style: OutlinedButton.styleFrom(
                      foregroundColor: ink,
                      backgroundColor: Colors.white,
                      alignment: Alignment.centerLeft,
                      side: const BorderSide(color: Color(0xFFD2E2D9)),
                    ),
                    onPressed: () =>
                        openPage<void>(context, const SearchPage()),
                    child: const Row(
                      children: [
                        Icon(Icons.search, color: forest),
                        SizedBox(width: 9),
                        Expanded(
                          child: Text(
                            'Tìm sản phẩm, gian hàng',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            Expanded(
              child: IndexedStack(
                index: _tab == 0 ? 0 : 1,
                children: [
                  const HomeFeed(),
                  switch (_tab) {
                    1 => const SingleChildScrollView(
                      padding: EdgeInsets.only(top: 8),
                      child: CategoryTiles(full: true),
                    ),
                    2 => const NotificationsPanel(),
                    3 => const AccountPanel(),
                    _ => const SizedBox.shrink(),
                  },
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: NavigationBar(
        height: 66,
        selectedIndex: _tab,
        onDestinationSelected: (index) => setState(() => _tab = index),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: 'Trang chủ',
          ),
          NavigationDestination(
            icon: Icon(Icons.grid_view_outlined),
            selectedIcon: Icon(Icons.grid_view),
            label: 'Danh mục',
          ),
          NavigationDestination(
            icon: Icon(Icons.notifications_none),
            selectedIcon: Icon(Icons.notifications),
            label: 'Thông báo',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            selectedIcon: Icon(Icons.person),
            label: 'Tôi',
          ),
        ],
      ),
    );
  }
}

class AccountPanel extends StatelessWidget {
  const AccountPanel({super.key});

  @override
  Widget build(BuildContext context) {
    final scope = MarketScope.of(context);
    final session = scope.session;
    return ListView(
      padding: const EdgeInsets.all(13),
      children: [
        Container(
          padding: const EdgeInsets.all(17),
          decoration: BoxDecoration(
            color: forest,
            borderRadius: BorderRadius.circular(18),
          ),
          child: Row(
            children: [
              const CircleAvatar(
                radius: 24,
                backgroundColor: mint,
                child: Icon(Icons.person_outline, color: forest),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  session?.fullName ?? 'Khách mua sắm',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 21,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 10),
        if (session == null) ...[
          FilledButton(onPressed: scope.login, child: const Text('Đăng nhập')),
          TextButton(
            onPressed: () => openPage<void>(context, const RegisterPage()),
            child: const Text('Đăng ký người mua'),
          ),
        ] else ...[
          _option(
            Icons.receipt_long_outlined,
            'Đơn mua',
            () => openPage<void>(context, const BuyerOrdersScreen()),
          ),
          _option(
            Icons.badge_outlined,
            'Hồ sơ',
            () => openPage<void>(context, const _ProfilePage()),
          ),
          _option(
            Icons.lock_outline,
            'Đổi mật khẩu',
            () => openPage<void>(context, const _PasswordPage()),
          ),
        ],
        _option(Icons.settings_outlined, 'Cài đặt máy chủ', scope.settings),
        if (session != null) _option(Icons.logout, 'Đăng xuất', scope.logout),
      ],
    );
  }

  Widget _option(IconData icon, String title, VoidCallback onTap) => Card(
    child: ListTile(
      leading: Icon(icon, color: forest),
      title: Text(title),
      trailing: const Icon(Icons.chevron_right),
      onTap: onTap,
    ),
  );
}

class _ProfilePage extends StatelessWidget {
  const _ProfilePage();

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return Scaffold(
      appBar: AppBar(title: const Text('Hồ sơ')),
      body: ResourcePage<Json>(
        load: () => api.get('/api/auth/me'),
        builder: (data, refresh) => RefreshIndicator(
          onRefresh: refresh,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              ListTile(
                leading: const Icon(Icons.person_outline),
                title: const Text('Họ và tên'),
                subtitle: Text(string(data, 'full_name')),
              ),
              ListTile(
                leading: const Icon(Icons.mail_outline),
                title: const Text('Email'),
                subtitle: Text(string(data, 'email')),
              ),
              ListTile(
                leading: const Icon(Icons.phone_outlined),
                title: const Text('Điện thoại'),
                subtitle: Text(string(data, 'phone', 'Chưa cung cấp')),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class RegisterPage extends StatelessWidget {
  const RegisterPage({super.key});

  @override
  Widget build(BuildContext context) {
    final scope = MarketScope.of(context);
    return _CredentialsForm(
      title: 'Đăng ký người mua',
      button: 'Tạo tài khoản',
      fields: const [
        ('Họ và tên', TextInputType.name, false, true),
        ('Email', TextInputType.emailAddress, false, true),
        ('Điện thoại (không bắt buộc)', TextInputType.phone, false, false),
        ('Mật khẩu', TextInputType.visiblePassword, true, true),
      ],
      submit: (values) => scope.register({
        'full_name': values[0].trim(),
        'email': values[1].trim(),
        'phone': values[2].trim().isEmpty ? null : values[2].trim(),
        'password': values[3],
        'role': 'Buyer',
      }),
    );
  }
}

class _PasswordPage extends StatelessWidget {
  const _PasswordPage();

  @override
  Widget build(BuildContext context) => _CredentialsForm(
    title: 'Đổi mật khẩu',
    button: 'Lưu mật khẩu',
    fields: const [
      ('Mật khẩu hiện tại', TextInputType.visiblePassword, true, true),
      ('Mật khẩu mới', TextInputType.visiblePassword, true, true),
    ],
    submit: (values) =>
        MarketScope.of(context).changePassword(values[0], values[1]),
    success: 'Đã đổi mật khẩu và cập nhật phiên đăng nhập.',
  );
}

class _CredentialsForm extends StatefulWidget {
  const _CredentialsForm({
    required this.title,
    required this.button,
    required this.fields,
    required this.submit,
    this.success,
  });
  final String title, button;
  final List<(String, TextInputType, bool, bool)> fields;
  final Future<void> Function(List<String>) submit;
  final String? success;

  @override
  State<_CredentialsForm> createState() => _CredentialsFormState();
}

class _CredentialsFormState extends State<_CredentialsForm> {
  final _form = GlobalKey<FormState>();
  late final _controllers = List.generate(
    widget.fields.length,
    (_) => TextEditingController(),
  );
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    for (final controller in _controllers) {
      controller.dispose();
    }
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
      await widget.submit(
        _controllers.map((controller) => controller.text).toList(),
      );
      if (mounted) {
        if (widget.success case final text?) message(context, text);
        Navigator.pop(context, true);
      }
    } catch (error) {
      if (mounted) setState(() => _error = errorText(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_busy,
    child: Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            for (final (index, field) in widget.fields.indexed)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: TextFormField(
                  controller: _controllers[index],
                  keyboardType: field.$2,
                  enabled: !_busy,
                  obscureText: field.$3,
                  decoration: InputDecoration(labelText: field.$1),
                  validator: (value) {
                    final text = value ?? '';
                    if (field.$4 && text.trim().isEmpty) {
                      return 'Vui lòng nhập thông tin.';
                    }
                    if (field.$2 == TextInputType.emailAddress &&
                        !RegExp(r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
                            .hasMatch(text.trim())) {
                      return 'Vui lòng nhập email hợp lệ.';
                    }
                    if (field.$3 &&
                        field.$1 != 'Mật khẩu hiện tại' &&
                        text.length < 6) {
                      return 'Mật khẩu cần ít nhất 6 ký tự.';
                    }
                    return null;
                  },
                ),
              ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Text(
                  _error!,
                  style: TextStyle(color: Theme.of(context).colorScheme.error),
                ),
              ),
            FilledButton(
              onPressed: _busy ? null : _submit,
              child: Text(_busy ? 'Đang xử lý…' : widget.button),
            ),
          ],
        ),
      ),
    ),
  );
}
