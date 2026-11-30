import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'market_models.dart';

class CartLine {
  const CartLine(this.product, this.quantity, {this.selected = true});

  factory CartLine.fromJson(Json json) => CartLine(
    Product.fromJson(json['product'] as Json),
    number(json, 'quantity').toInt(),
    selected: json['selected'] as bool? ?? true,
  );

  final Product product;
  final int quantity;
  final bool selected;
  num get total => product.price * quantity;

  Json toJson() => {
    'product': product.json,
    'quantity': quantity,
    'selected': selected,
  };
  Json toOrder() => {'product_id': product.id, 'quantity': quantity};
}

class CartState extends ChangeNotifier {
  CartState({this.storageKey});
  final String? storageKey;
  final _lines = <int, CartLine>{};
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
      if (line.quantity > 0) _lines[line.product.id] = line;
    }
    notifyListeners();
  }

  void add(Product product, int quantity) {
    final existing = _lines[product.id];
    final count = min((existing?.quantity ?? 0) + quantity, product.stock);
    if (count <= 0 || quantity <= 0) return;
    _lines[product.id] = CartLine(
      product,
      count,
      selected: existing?.selected ?? true,
    );
    _changed();
  }

  void quantity(int id, int quantity) {
    final line = _lines[id];
    if (line == null) return;
    if (quantity <= 0) {
      _lines.remove(id);
    } else {
      _lines[id] = CartLine(
        line.product,
        min(quantity, line.product.stock),
        selected: line.selected,
      );
    }
    _changed();
  }

  void select(Iterable<CartLine> lines, bool selected) {
    for (final line in lines) {
      final current = _lines[line.product.id];
      if (current != null) {
        _lines[line.product.id] = CartLine(
          current.product,
          current.quantity,
          selected: selected,
        );
      }
    }
    _changed();
  }

  void purchased(List<CartLine> lines) {
    for (final line in lines) {
      final current = _lines[line.product.id];
      if (current == null) continue;
      final remaining = current.quantity - line.quantity;
      if (remaining <= 0) {
        _lines.remove(line.product.id);
      } else {
        _lines[line.product.id] = CartLine(
          current.product,
          remaining,
          selected: current.selected,
        );
      }
    }
    _changed();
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
