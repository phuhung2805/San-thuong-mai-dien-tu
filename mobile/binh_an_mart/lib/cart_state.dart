import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'market_models.dart';

class CartLine {
  const CartLine(
    this.product,
    this.quantity, {
    this.selected = true,
    this.variant,
  });

  factory CartLine.fromJson(Json json) => CartLine(
    Product.fromJson(json['product'] as Json),
    number(json, 'quantity').toInt(),
    selected: json['selected'] as bool? ?? true,
    variant: json['variant'] is Json
        ? ProductVariant(json['variant'] as Json)
        : null,
  );

  final Product product;
  final int quantity;
  final bool selected;
  final ProductVariant? variant;
  (int, int?) get key => (product.id, variant?.id);
  int get stock => variant?.stock ?? product.stock;
  num get total => (variant?.price ?? product.price) * quantity;

  Json toJson() => {
    'product': product.json,
    'quantity': quantity,
    'selected': selected,
    if (variant != null) 'variant': variant!.json,
  };
  Json toOrder() => {
    'product_id': product.id,
    'quantity': quantity,
    if (variant != null) 'variant_id': variant!.id,
  };
}

class CartState extends ChangeNotifier {
  CartState({this.storageKey});
  final String? storageKey;
  final _lines = <(int, int?), CartLine>{};
  Future<void> _writes = Future.value();

  List<CartLine> get lines => List.unmodifiable(_lines.values);
  List<CartLine> get selected => lines.where((line) => line.selected).toList();
  int get count => lines.fold(0, (count, line) => count + line.quantity);
  Map<int, List<CartLine>> get shops {
    final shops = <int, List<CartLine>>{};
    for (final line in lines) {
      (shops[line.product.shopId] ??= []).add(line);
    }
    return shops;
  }

  Future<void> restore() async {
    final key = storageKey;
    if (key == null) return;
    final saved = await SharedPreferencesAsync().getString(key);
    if (saved == null) return;
    for (final json in objects(jsonDecode(saved))) {
      final line = CartLine.fromJson(json);
      if (line.quantity > 0) _lines[line.key] = line;
    }
    notifyListeners();
  }

  void add(Product product, int quantity, {ProductVariant? variant}) {
    if (product.variants.isNotEmpty && variant == null) return;
    final key = (product.id, variant?.id);
    final existing = _lines[key];
    final count = min(
      (existing?.quantity ?? 0) + quantity,
      variant?.stock ?? product.stock,
    );
    if (count <= 0 || quantity <= 0) return;
    _lines[key] = CartLine(
      product,
      count,
      selected: existing?.selected ?? true,
      variant: variant,
    );
    _changed();
  }

  void quantity(int id, int quantity, {int? variantId}) {
    final key = (id, variantId);
    final line = _lines[key];
    if (line == null) return;
    if (quantity <= 0) {
      _lines.remove(key);
    } else {
      _lines[key] = CartLine(
        line.product,
        min(quantity, line.stock),
        selected: line.selected,
        variant: line.variant,
      );
    }
    _changed();
  }

  void select(Iterable<CartLine> lines, bool selected) {
    for (final line in lines) {
      final current = _lines[line.key];
      if (current != null) {
        _lines[line.key] = CartLine(
          current.product,
          current.quantity,
          selected: selected,
          variant: current.variant,
        );
      }
    }
    _changed();
  }

  void purchased(List<CartLine> lines) {
    for (final line in lines) {
      final current = _lines[line.key];
      if (current == null) continue;
      final remaining = current.quantity - line.quantity;
      if (remaining <= 0) {
        _lines.remove(line.key);
      } else {
        _lines[line.key] = CartLine(
          current.product,
          remaining,
          selected: current.selected,
          variant: current.variant,
        );
      }
    }
    _changed();
  }

  void removeUnavailable(Set<int> checked, Set<int> available) {
    final before = _lines.length;
    _lines.removeWhere(
      (key, _) => checked.contains(key.$1) && !available.contains(key.$1),
    );
    if (_lines.length != before) _changed();
  }

  void _changed() {
    notifyListeners();
    final key = storageKey;
    if (key == null) return;
    final snapshot = jsonEncode(lines.map((line) => line.toJson()).toList());
    _writes = _writes
        .then((_) => SharedPreferencesAsync().setString(key, snapshot))
        .catchError((Object error, StackTrace stack) {
          FlutterError.reportError(
            FlutterErrorDetails(exception: error, stack: stack),
          );
        });
    unawaited(_writes);
  }
}

num subtotal(Iterable<CartLine> lines) =>
    lines.fold(0, (sum, line) => sum + line.total);
