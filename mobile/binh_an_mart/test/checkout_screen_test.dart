import 'dart:async';
import 'dart:convert';

import 'package:binh_an_mart/cart_state.dart';
import 'package:binh_an_mart/device_store.dart';
import 'package:binh_an_mart/main.dart';
import 'package:binh_an_mart/market_api.dart';
import 'package:binh_an_mart/market_models.dart';
import 'package:binh_an_mart/market_scope.dart';
import 'package:binh_an_mart/models.dart';
import 'package:binh_an_mart/ui/cart_checkout.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

import 'market_test.dart' show reply, sample;

final _server = Uri.parse('http://192.168.0.10:8000');
const _buyer = DriverSession(
  token: 'test-token',
  role: 'Buyer',
  fullName: 'Người mua',
  userId: 17,
);
const _newAddress = '12 Tràng Tiền, Hà Nội';
const _oldAddress = '30 Nguyễn Huệ, TP. Hồ Chí Minh';
const _profilePhone = '090 123 4567';
const _addressError = 'Vui lòng nhập địa chỉ có ít nhất 10 ký tự.';
const _phoneError = 'Nhập số điện thoại gồm 10 chữ số, bắt đầu bằng 0.';
final _fields = find.byType(TextFormField);
final _place = find.widgetWithText(FilledButton, 'Đặt hàng');

Future<void> _openCheckout(
  WidgetTester tester, {
  Future<http.Response> Function(http.Request)? onProfile,
  Future<http.Response> Function(http.Request)? onOrders,
  Future<http.Response> Function(http.Request)? onCheckout,
  int lineCount = 1,
}) async {
  tester.view.physicalSize = const Size(360, 800);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  final cart = CartState();
  addTearDown(cart.dispose);
  final client = MockClient((request) async {
    switch (request.url.path) {
      case '/api/orders/shipping-quote':
        return reply([
          {'shop_id': 2, 'shipping_fee': 20000},
        ]);
      case '/api/auth/me':
        expect(request.method, 'GET');
        expect(request.headers['authorization'], 'Bearer ${_buyer.token}');
        return onProfile == null
            ? reply({'phone': _profilePhone})
            : onProfile(request);
      case '/api/buyer/orders':
        expect(request.method, 'GET');
        expect(request.headers['authorization'], 'Bearer ${_buyer.token}');
        return onOrders == null ? reply([]) : onOrders(request);
      case '/api/orders/checkout':
        expect(request.method, 'POST');
        return onCheckout == null
            ? fail('Không được gửi đơn hàng trong trường hợp này.')
            : onCheckout(request);
      default:
        fail('Đường dẫn ngoài dự kiến: ${request.url.path}');
    }
  });
  addTearDown(client.close);
  final api = MarketApi(_server, client, session: _buyer);
  await tester.pumpWidget(
    MaterialApp(
      theme: driverTheme(),
      builder: (_, child) => MarketScope(
        api: api,
        session: _buyer,
        cart: cart,
        login: () async => false,
        register: (_) async {},
        changePassword: (_, _) async {},
        logout: () {},
        settings: () {},
        child: child!,
      ),
      home: CheckoutScreen([
        for (var i = 0; i < lineCount; i++)
          CartLine(Product.fromJson({...sample, 'id': i + 1}), 1),
      ], fromCart: false),
    ),
  );
  await tester.pumpAndSettle();
}

String _fieldText(WidgetTester tester, int index) =>
    tester.widget<TextFormField>(_fields.at(index)).controller!.text;

Future<void> _showSubmit(WidgetTester tester) async {
  await tester.pumpAndSettle();
  await tester.ensureVisible(_place);
  await tester.pumpAndSettle();
  expect(_place.hitTestable(), findsOneWidget);
}

void main() {
  setUp(() {
    final previous = SharedPreferencesAsyncPlatform.instance;
    SharedPreferencesAsyncPlatform.instance =
        InMemorySharedPreferencesAsync.empty();
    addTearDown(() => SharedPreferencesAsyncPlatform.instance = previous);
  });

  test('Lưu tối đa ba địa chỉ khác nhau theo máy chủ và người mua', () async {
    final store = DeviceStore();
    const third = '18 Phan Đình Phùng, Hà Nội';
    const fourth = '56 Lê Lợi, Đà Nẵng';
    for (final address in [
      _oldAddress,
      _newAddress,
      third,
      fourth,
      _newAddress,
    ]) {
      await store.saveRecentAddress(_server, _buyer.userId, address);
    }
    expect(await store.readRecentAddresses(_server, _buyer.userId), [
      _newAddress,
      fourth,
      third,
    ]);
    expect(
      await store.readRecentAddresses(_server, _buyer.userId + 1),
      isEmpty,
    );
    expect(
      await store.readRecentAddresses(
        Uri.parse('http://localhost'),
        _buyer.userId,
      ),
      isEmpty,
    );
  });

  testWidgets('Điền số hồ sơ và địa chỉ đã lưu, chọn địa chỉ bằng chip', (
    tester,
  ) async {
    final store = DeviceStore();
    await store.saveRecentAddress(_server, _buyer.userId, _oldAddress);
    await store.saveRecentAddress(_server, _buyer.userId, _newAddress);
    await _openCheckout(
      tester,
      onOrders: (_) async => fail('Đã có địa chỉ lưu trên thiết bị.'),
    );
    expect(_fieldText(tester, 0), _newAddress);
    expect(_fieldText(tester, 1), _profilePhone);
    expect(find.text('Địa chỉ gần đây'), findsOneWidget);
    await tester.tap(find.widgetWithText(ActionChip, _oldAddress));
    await tester.pump();
    expect(_fieldText(tester, 0), _oldAddress);
  });

  testWidgets('Dùng địa chỉ đơn mới nhất khi người mua chưa lưu địa chỉ', (
    tester,
  ) async {
    await DeviceStore().saveRecentAddress(
      _server,
      _buyer.userId + 1,
      _oldAddress,
    );
    await _openCheckout(
      tester,
      onOrders: (_) async => reply([
        {'shipping_address': _newAddress},
        {'shipping_address': _oldAddress},
      ]),
    );
    expect(_fieldText(tester, 0), _newAddress);
    expect(_fieldText(tester, 1), _profilePhone);
    expect(find.byType(ActionChip), findsNothing);
  });

  testWidgets('Phản hồi điền sẵn đến muộn giữ nguyên thông tin đã nhập', (
    tester,
  ) async {
    final profile = Completer<http.Response>();
    final orders = Completer<http.Response>();
    await _openCheckout(
      tester,
      onProfile: (_) => profile.future,
      onOrders: (_) => orders.future,
    );
    await tester.enterText(_fields.at(0), _oldAddress);
    await tester.enterText(_fields.at(1), '0987654321');
    profile.complete(reply({'phone': _profilePhone}));
    orders.complete(
      reply([
        {'shipping_address': _newAddress},
      ]),
    );
    await tester.pumpAndSettle();
    expect(_fieldText(tester, 0), _oldAddress);
    expect(_fieldText(tester, 1), '0987654321');
  });

  testWidgets('Báo lỗi tại trường địa chỉ và điện thoại kể cả với giỏ dài', (
    tester,
  ) async {
    await _openCheckout(
      tester,
      onProfile: (_) async => reply({'phone': null}),
      lineCount: 20,
    );
    await _showSubmit(tester);
    await tester.tap(_place);
    await tester.pumpAndSettle();
    expect(find.text(_addressError).hitTestable(), findsOneWidget);
    expect(find.text(_phoneError).hitTestable(), findsOneWidget);

    await tester.enterText(_fields.at(0), '  12 phố  ');
    for (final phone in [
      '1234567890',
      '090123456',
      '+84901234567',
      '090-1234567',
    ]) {
      await tester.enterText(_fields.at(1), phone);
      await _showSubmit(tester);
      await tester.tap(_place);
      await tester.pumpAndSettle();
      expect(find.text(_addressError), findsOneWidget);
      expect(find.text(_phoneError), findsOneWidget);
    }
  });

  testWidgets('Chặn bấm hai lần và chỉ lưu địa chỉ sau khi đặt thành công', (
    tester,
  ) async {
    final order = Completer<http.Response>();
    final store = DeviceStore();
    final submissions = <Json>[];
    await _openCheckout(
      tester,
      onCheckout: (request) {
        submissions.add(jsonDecode(request.body) as Json);
        return order.future;
      },
    );
    await tester.enterText(_fields.at(0), '  $_newAddress  ');
    await _showSubmit(tester);
    await tester.tap(_place);
    await tester.tap(_place);
    await tester.pumpAndSettle();
    final busy = find.widgetWithText(FilledButton, 'Đang xử lý…');
    expect(tester.widget<FilledButton>(busy).onPressed, isNull);
    expect(submissions, hasLength(1));
    expect(submissions.single['shipping_address'], _newAddress);
    expect(submissions.single['phone'], '0901234567');
    expect(await store.readRecentAddresses(_server, _buyer.userId), isEmpty);

    order.complete(reply({'orders': []}));
    await tester.pumpAndSettle();
    expect(find.text('Đặt hàng thành công'), findsOneWidget);
    expect(await store.readRecentAddresses(_server, _buyer.userId), [
      _newAddress,
    ]);
  });

  testWidgets('Đơn bị từ chối giữ nút đặt hàng và chưa lưu địa chỉ', (
    tester,
  ) async {
    await _openCheckout(
      tester,
      onOrders: (_) async => reply([
        {'shipping_address': _newAddress},
      ]),
      onCheckout: (_) async => reply({'detail': 'Sản phẩm đã hết hàng.'}, 400),
    );
    await _showSubmit(tester);
    await tester.tap(_place);
    await tester.pumpAndSettle();
    expect(find.text('Sản phẩm đã hết hàng.'), findsOneWidget);
    expect(tester.widget<FilledButton>(_place).onPressed, isNotNull);
    expect(
      await DeviceStore().readRecentAddresses(_server, _buyer.userId),
      isEmpty,
    );
  });
}
