import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:http/io_client.dart';

import 'api_client.dart';
import 'cart_state.dart';
import 'device_store.dart';
import 'market_api.dart';
import 'market_models.dart';
import 'market_scope.dart';
import 'models.dart';
import 'ui/account.dart';
import 'ui/login_screen.dart';
import 'ui/market_widgets.dart';
import 'ui/packages_screen.dart';
import 'ui/seller.dart';
import 'ui/server_screen.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const MartApp());
}

class MartApp extends StatefulWidget {
  const MartApp({super.key});

  @override
  State<MartApp> createState() => _MartAppState();
}

class _MartAppState extends State<MartApp> {
  final _store = DeviceStore();
  final _http = IOClient(
    HttpClient()..connectionTimeout = const Duration(seconds: 10),
  );
  final _slowRequests = ValueNotifier<int>(0);
  final _navigator = GlobalKey<NavigatorState>();
  final _messenger = GlobalKey<ScaffoldMessengerState>();
  Uri? _server;
  DriverSession? _session;
  MarketApi? _api;
  CartState _cart = CartState();
  Future<void>? _clearing;
  bool _starting = true;
  bool _startupError = false;

  @override
  void initState() {
    super.initState();
    unawaited(_restore());
  }

  @override
  void dispose() {
    _cart.dispose();
    _http.close();
    _slowRequests.dispose();
    super.dispose();
  }

  void _updateSlowRequests(bool waiting) {
    if (mounted) _slowRequests.value += waiting ? 1 : -1;
  }

  Future<CartState> _loadCart(Uri? server) async {
    final cart = CartState(storageKey: server == null ? null : 'cart:$server');
    try {
      await cart.restore();
      return cart;
    } catch (_) {
      cart.dispose();
      rethrow;
    }
  }

  Future<void> _restore() async {
    setState(() {
      _starting = true;
      _startupError = false;
    });
    try {
      final server = await _store.readServer();
      final session = server == null ? null : await _store.readSession(server);
      final cart = await _loadCart(server);
      if (!mounted) {
        cart.dispose();
        return;
      }
      setState(() {
        _server = server;
        _cart.dispose();
        _cart = cart;
        _useSession(session);
      });
    } catch (_) {
      if (mounted) setState(() => _startupError = true);
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  void _useSession(DriverSession? session) {
    _session = session;
    final server = _server;
    _api = server == null
        ? null
        : MarketApi(
            server,
            _http,
            session: session,
            onSlowRequest: _updateSlowRequests,
            onSessionExpired: session == null
                ? null
                : () => _endSession(session, notice: sessionExpired),
          );
  }

  Future<void> _saveSession(DriverSession session) async {
    if (!const ['Buyer', 'Shop', 'Shipper'].contains(session.role)) {
      throw const ApiException(
        'Ứng dụng hỗ trợ tài khoản người mua, gian hàng và tài xế.',
      );
    }
    final server = _server!;
    await _clearing;
    try {
      await _store.saveSession(server, session);
    } catch (_) {
      throw const ApiException('Không lưu được phiên đăng nhập trên thiết bị.');
    }
    if (mounted && _server == server) setState(() => _useSession(session));
  }

  Future<void> _register(Json body) async {
    final result = await _api!.post('/api/auth/register', body, false);
    await _saveSession(DriverSession.fromJson(result));
  }

  Future<void> _changePassword(String oldPassword, String newPassword) async {
    final previous = _session!;
    final result = await _api!.post('/api/auth/change-password', {
      'old_password': oldPassword,
      'new_password': newPassword,
    });
    if (_session != previous) return;
    final newSession = DriverSession.fromJson({
      ...previous.toJson(),
      'access_token': result['access_token'],
    });
    try {
      await _saveSession(newSession);
    } on ApiException {
      _endSession(previous, notice: 'Mật khẩu đã đổi. Vui lòng đăng nhập lại.');
    }
  }

  void _endSession(DriverSession expected, {String? notice}) {
    if (!mounted || _session != expected) return;
    _navigator.currentState?.popUntil((route) => route.isFirst);
    setState(() => _useSession(null));
    _clearing = _forgetSession();
    if (notice != null) _show(notice);
  }

  Future<void> _forgetSession() async {
    try {
      await _store.clearSession();
    } catch (_) {
      if (mounted) {
        _show('Không xóa được phiên đăng nhập đã lưu trên thiết bị.');
      }
    }
  }

  void _show(String text) =>
      _messenger.currentState?.showSnackBar(SnackBar(content: Text(text)));

  void _logout() {
    final session = _session;
    final api = _api;
    if (session == null || api == null) return;
    _endSession(session);
    unawaited(
      api.post('/api/auth/logout').then<void>((_) {}, onError: (Object _) {}),
    );
  }

  Future<bool> _openLogin() async {
    final navigator = _navigator.currentState!;
    final server = _server!;
    final result = await navigator.push<bool>(
      MaterialPageRoute(
        builder: (context) => LoginScreen(
          server: server,
          onSettings: _openSettings,
          onRegister: () async {
            final registered = await openPage<bool>(
              context,
              const RegisterPage(),
            );
            if (registered == true && context.mounted) {
              Navigator.pop(context, true);
            }
          },
          onLogin: (email, password) async {
            final session = await MarketApi(
              server,
              _http,
              onSlowRequest: _updateSlowRequests,
            ).login(email, password, driverOnly: false);
            await _saveSession(session);
            if (context.mounted) Navigator.pop(context, true);
          },
          onOtp: (token, code) async {
            final session = await MarketApi(
              server,
              _http,
              onSlowRequest: _updateSlowRequests,
            ).loginOtp(token, code);
            await _saveSession(session);
            if (context.mounted) Navigator.pop(context, true);
          },
        ),
      ),
    );
    if (result == true && _session?.role != 'Buyer') {
      navigator.popUntil((route) => route.isFirst);
    }
    return result == true && _session?.role == 'Buyer';
  }

  Future<void> _saveServer(Uri server) async {
    if (server == _server) return;
    CartState? cart;
    try {
      cart = await _loadCart(server);
      await _clearing;
      await _store.clearSession();
      await _store.saveServer(server);
    } catch (_) {
      cart?.dispose();
      throw const ApiException('Không lưu được cài đặt máy chủ.');
    }
    if (!mounted) {
      cart.dispose();
      return;
    }
    setState(() {
      _server = server;
      _cart.dispose();
      _cart = cart!;
      _useSession(null);
    });
  }

  ServerScreen _settings({Uri? current}) => ServerScreen(
    current: current,
    onCheck: (server) => MarketApi(server, _http).checkHealth(),
    onSave: _saveServer,
  );

  Future<void> _openSettings() async {
    final oldServer = _server;
    final nav = _navigator.currentState!;
    await nav.push<void>(
      MaterialPageRoute(builder: (_) => _settings(current: oldServer)),
    );
    if (mounted && oldServer != _server) nav.popUntil((route) => route.isFirst);
  }

  Widget _home() {
    if (_starting) {
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    }
    if (_startupError) {
      return Scaffold(
        body: EmptyPanel(
          'Không đọc được cài đặt đã lưu trên thiết bị.',
          retry: _restore,
        ),
      );
    }
    if (_server == null) return _settings();
    return switch (_session?.role) {
      'Shipper' => PackagesScreen(
        key: ObjectKey(_session),
        api: _api!,
        onSettings: _openSettings,
        onLogout: _logout,
      ),
      'Shop' => SellerScreen(key: ObjectKey(_session)),
      _ => BuyerShell(key: ValueKey(_server)),
    };
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    navigatorKey: _navigator,
    scaffoldMessengerKey: _messenger,
    debugShowCheckedModeBanner: false,
    title: 'Bình An Mart',
    locale: const Locale('vi', 'VN'),
    supportedLocales: const [Locale('vi', 'VN')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: driverTheme(),
    builder: (_, child) => MarketScope(
      api: _api,
      session: _session,
      cart: _cart,
      login: _openLogin,
      register: _register,
      changePassword: _changePassword,
      logout: _logout,
      settings: _openSettings,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(child: child!),
          ValueListenableBuilder(
            valueListenable: _slowRequests,
            builder: (context, count, _) {
              if (count == 0) return const SizedBox.shrink();
              return Material(
                color: Theme.of(context).colorScheme.primaryContainer,
                child: SafeArea(
                  top: false,
                  minimum: const EdgeInsets.all(12),
                  child: Semantics(
                    liveRegion: true,
                    child: const Text(
                      serverStarting,
                      textAlign: TextAlign.center,
                    ),
                  ),
                ),
              );
            },
          ),
        ],
      ),
    ),
    home: _home(),
  );
}

ThemeData driverTheme() {
  final colors = ColorScheme.fromSeed(
    seedColor: forest,
    primary: forest,
    surface: const Color(0xFFFCFEFD),
  );
  final border = OutlineInputBorder(borderRadius: BorderRadius.circular(14));
  return ThemeData(
    colorScheme: colors,
    scaffoldBackgroundColor: paper,
    appBarTheme: const AppBarTheme(
      backgroundColor: paper,
      foregroundColor: ink,
      titleTextStyle: TextStyle(
        color: ink,
        fontSize: 19,
        fontWeight: FontWeight.w800,
      ),
    ),
    navigationBarTheme: const NavigationBarThemeData(indicatorColor: mint),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: colors.surface,
      border: border,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(minimumSize: const Size(0, 48)),
    ),
    cardTheme: CardThemeData(
      color: colors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: BorderSide(color: colors.outlineVariant),
      ),
    ),
    chipTheme: const ChipThemeData(showCheckmark: false),
  );
}
