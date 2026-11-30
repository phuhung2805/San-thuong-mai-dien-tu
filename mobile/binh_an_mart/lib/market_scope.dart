import 'package:flutter/material.dart';

import 'cart_state.dart';
import 'market_api.dart';
import 'models.dart';

class MarketScope extends InheritedWidget {
  const MarketScope({
    super.key,
    required super.child,
    required this.api,
    required this.session,
    required this.cart,
    required this.login,
    required this.register,
    required this.changePassword,
    required this.logout,
    required this.settings,
  });

  final MarketApi? api;
  final DriverSession? session;
  final CartState cart;
  final Future<bool> Function() login;
  final Future<void> Function(Map<String, dynamic>) register;
  final Future<void> Function(String, String) changePassword;
  final VoidCallback logout, settings;

  static MarketScope of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<MarketScope>()!;

  @override
  bool updateShouldNotify(MarketScope oldWidget) =>
      api != oldWidget.api ||
      session != oldWidget.session ||
      cart != oldWidget.cart;
}

Future<T?> openPage<T>(BuildContext context, Widget page) =>
    Navigator.of(context).push<T>(MaterialPageRoute(builder: (_) => page));
