import 'dart:convert';

import 'package:binh_an_mart/cart_state.dart';
import 'package:binh_an_mart/main.dart';
import 'package:binh_an_mart/market_api.dart';
import 'package:binh_an_mart/market_models.dart';
import 'package:binh_an_mart/market_scope.dart';
import 'package:binh_an_mart/models.dart';
import 'package:binh_an_mart/ui/cart_checkout.dart';
import 'package:binh_an_mart/ui/catalog.dart';
import 'package:binh_an_mart/ui/login_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';
import 'package:shared_preferences_platform_interface/in_memory_shared_preferences_async.dart';
import 'package:shared_preferences_platform_interface/shared_preferences_async_platform_interface.dart';

import 'market_test.dart' show reply, sample;

final _server = Uri.parse('http://localhost:8000');
const _buyer = DriverSession(
  token: 'buyer-token',
  userId: 1,
  fullName: 'Người mua',
  role: 'Buyer',
);

Widget _app(
  Widget home,
  MockClient client,
  CartState cart, {
  DriverSession? buyer,
}) {
  return MaterialApp(
    theme: driverTheme(),
    builder: (_, child) => MarketScope(
      api: MarketApi(_server, client, session: buyer),
      session: buyer,
      cart: cart,
      login: () async => false,
      register: (_) async {},
      changePassword: (_, _) async {},
      logout: () {},
      settings: () {},
      child: child!,
    ),
    home: home,
  );
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('Đăng nhập chuyển sang OTP rồi nhận phiên đăng nhập', (
    tester,
  ) async {
    DriverSession? session;
    final client = MockClient((request) async {
      if (request.url.path == '/api/auth/login') {
        expect(jsonDecode(request.body)['password'], 'local-test');
        return reply({'otp_required': true, 'otp_token': 'challenge'});
      }
      expect(request.url.path, '/api/auth/login/otp');
      expect(request.headers['authorization'], isNull);
      expect(jsonDecode(request.body), {
        'otp_token': 'challenge',
        'code': '012345',
      });
      return reply({
        'access_token': _buyer.token,
        'user_id': 1,
        'role': 'Buyer',
        'full_name': 'Người mua',
      });
    });
    addTearDown(client.close);
    final api = MarketApi(_server, client);
    await tester.pumpWidget(
      MaterialApp(
        home: LoginScreen(
          server: _server,
          onSettings: () {},
          onLogin: (email, password) async {
            session = await api.login(email, password, driverOnly: false);
          },
          onOtp: (token, code) async {
            session = await api.loginOtp(token, code);
          },
        ),
      ),
    );
    await tester.enterText(
      find.byType(TextFormField).at(0),
      'buyer@example.com',
    );
    await tester.enterText(find.byType(TextFormField).at(1), 'local-test');
    await _tap(tester, find.widgetWithText(FilledButton, 'Đăng nhập'));
    expect(session, isNull);
    expect(find.text('Mã xác thực 6 chữ số'), findsOneWidget);
    await tester.enterText(find.byType(TextFormField), '123');
    await _tap(tester, find.widgetWithText(FilledButton, 'Xác thực mã OTP'));
    expect(find.text('Vui lòng nhập đủ 6 chữ số.'), findsOneWidget);
    await tester.enterText(find.byType(TextFormField), '012345');
    await _tap(tester, find.widgetWithText(FilledButton, 'Xác thực mã OTP'));
    expect(session?.token, _buyer.token);
  });

  testWidgets('Chọn phân loại để xem giá, tồn kho và thêm từng SKU vào giỏ', (
    tester,
  ) async {
    final client = MockClient((request) async {
      expect(request.url.path, '/api/discovery/products/8');
      return reply({
        ...sample,
        'category': 'Nhà cửa & Đời sống',
        'subcategory': 'Nhà bếp',
        'variants': [
          {'id': 82, 'name': 'Xanh / 500 ml', 'price': 77000, 'stock': 2},
          {'id': 83, 'name': 'Đen / 750 ml', 'price': 85000, 'stock': 1},
          {'id': 84, 'name': 'Đỏ / 500 ml', 'price': 77000, 'stock': 0},
        ],
      });
    });
    final cart = CartState();
    addTearDown(client.close);
    addTearDown(cart.dispose);
    await tester.pumpWidget(_app(const ProductPage(8), client, cart));
    await tester.pumpAndSettle();
    expect(
      find.text('Nhà cửa & Đời sống › Nhà bếp › Bình giữ nhiệt'),
      findsOneWidget,
    );
    final add = find.widgetWithText(OutlinedButton, 'Thêm vào giỏ');
    expect(tester.widget<OutlinedButton>(add).onPressed, isNull);
    await tester.scrollUntilVisible(
      find.text('Đỏ / 500 ml'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    await _tap(tester, find.text('Đỏ / 500 ml'));
    expect(tester.widget<OutlinedButton>(add).onPressed, isNull);
    await _tap(tester, find.text('Xanh / 500 ml'));
    expect(find.text('Còn 2 sản phẩm'), findsOneWidget);
    expect(find.text('77.000₫', skipOffstage: false), findsOneWidget);
    await _tap(tester, add);
    await tester.pump(const Duration(seconds: 4));
    await tester.pumpAndSettle();
    await _tap(tester, find.text('Đen / 750 ml'));
    await _tap(tester, add);
    expect(cart.lines.map((line) => line.toOrder()['variant_id']), [82, 83]);
    expect(cart.lines.map((line) => line.total), [77000, 85000]);
    expect(
      CartLine.fromJson(cart.lines.first.toJson()).variant?.name,
      'Xanh / 500 ml',
    );
  });

  testWidgets('Bộ lọc gửi danh mục con, khoảng giá, đánh giá và tồn kho', (
    tester,
  ) async {
    final products = <Map<String, String>>[];
    final client = MockClient((request) async {
      if (request.url.path == '/api/discovery/category-tree') {
        return reply([
          {
            'id': 11,
            'name': 'Điện thoại',
            'children': [
              {'id': 12, 'name': 'Ốp lưng'},
            ],
          },
        ]);
      }
      expect(request.url.path, '/api/discovery/products');
      products.add(request.url.queryParameters);
      return reply([sample]);
    });
    final cart = CartState();
    addTearDown(client.close);
    addTearDown(cart.dispose);
    await tester.pumpWidget(_app(const CatalogPage(), client, cart));
    await tester.pumpAndSettle();
    await _tap(tester, find.text('Bộ lọc'));
    await _tap(tester, find.byType(DropdownButtonFormField<int>));
    await _tap(tester, find.textContaining('Ốp lưng').last);
    await tester.enterText(
      find.widgetWithText(TextField, 'Giá thấp nhất'),
      '12000',
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Giá cao nhất'),
      '90000',
    );
    await _tap(tester, find.byType(DropdownButtonFormField<num>));
    await _tap(tester, find.text('4 sao').last);
    await _tap(tester, find.text('Chỉ còn hàng'));
    await _tap(tester, find.text('Áp dụng'));
    expect(products.last, containsPair('category_id', '12'));
    expect(products.last, containsPair('min_price', '12000'));
    expect(products.last, containsPair('max_price', '90000'));
    expect(products.last, containsPair('min_rating', '4'));
    expect(products.last, containsPair('in_stock', 'true'));
  });

  testWidgets(
    'Thanh toán chọn mã, cộng giảm giá từ máy chủ và gửi mã đã áp dụng',
    (tester) async {
      final previous = SharedPreferencesAsyncPlatform.instance;
      SharedPreferencesAsyncPlatform.instance =
          InMemorySharedPreferencesAsync.empty();
      addTearDown(() => SharedPreferencesAsyncPlatform.instance = previous);
      final orderLine = CartLine(Product.fromJson(sample), 1);
      Json? placed;
      final client = MockClient((request) async {
        switch (request.url.path) {
          case '/api/auth/me':
            return reply({'phone': '0901234567'});
          case '/api/buyer/orders':
            return reply([
              {'shipping_address': '12 Tràng Tiền, Hà Nội'},
            ]);
          case '/api/orders/shipping-quote':
            return reply([
              {'shop_id': 2, 'shipping_fee': 20000},
            ]);
          case '/api/vouchers':
            expect(jsonDecode(request.url.queryParameters['items']!), [
              orderLine.toOrder(),
            ]);
            return reply([
              {'code': 'BINHAN10', 'scope': 'PLATFORM', 'discount': 10000},
            ]);
          case '/api/vouchers/preview':
            expect(jsonDecode(request.body), {
              'items': [orderLine.toOrder()],
              'platform_voucher': 'BINHAN10',
            });
            return reply({
              'subtotal': '69000',
              'discount': 10000,
              'platform_discount': 10000,
              'shop_discount': 0,
            });
          case '/api/orders/checkout':
            placed = jsonDecode(request.body) as Json;
            return reply({
              'orders': [
                {'order_id': 1, 'final_amount': 79000},
              ],
            });
          default:
            fail('Đường dẫn ngoài dự kiến: ${request.url.path}');
        }
      });
      final cart = CartState();
      addTearDown(client.close);
      addTearDown(cart.dispose);
      await tester.pumpWidget(
        _app(
          CheckoutScreen([orderLine], fromCart: false),
          client,
          cart,
          buyer: _buyer,
        ),
      );
      await tester.pumpAndSettle();
      await _tap(tester, find.text('Mã giảm giá'));
      await _tap(tester, find.text('Xem mã có thể dùng'));
      await _tap(tester, find.textContaining('BINHAN10'));
      await _tap(tester, find.text('Áp dụng'));
      expect(find.text('Đã áp dụng mã giảm giá.'), findsOneWidget);
      expect(find.text('79.000₫'), findsOneWidget);
      await _tap(tester, find.widgetWithText(FilledButton, 'Đặt hàng'));
      expect(placed?['platform_voucher'], 'BINHAN10');
      expect(placed?['items'], [orderLine.toOrder()]);
    },
  );
}
