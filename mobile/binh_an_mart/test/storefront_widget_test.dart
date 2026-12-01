import 'dart:convert';

import 'package:binh_an_mart/cart_state.dart';
import 'package:binh_an_mart/main.dart';
import 'package:binh_an_mart/market_api.dart';
import 'package:binh_an_mart/market_models.dart';
import 'package:binh_an_mart/market_scope.dart';
import 'package:binh_an_mart/ui/account.dart';
import 'package:binh_an_mart/ui/cart_checkout.dart';
import 'package:binh_an_mart/ui/market_widgets.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';

import 'market_test.dart' show reply, sample;

void main() {
  Widget app(Widget home, CartState cart, MockClient client) => MaterialApp(
    theme: driverTheme(),
    builder: (_, child) => MarketScope(
      api: MarketApi(Uri.parse('http://192.168.0.10:8000'), client),
      session: null,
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

  Future<void> phone(WidgetTester tester) async {
    tester.view.physicalSize = const Size(360, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
  }

  testWidgets(
    'Trang chủ có thanh tìm kiếm, danh mục và tải cả hai dải sản phẩm',
    (tester) async {
      await phone(tester);
      final requests = <Map<String, String>>[];
      final client = MockClient((request) async {
        requests.add(request.url.queryParameters);
        return reply([sample]);
      });
      final cart = CartState();
      addTearDown(cart.dispose);
      await tester.pumpWidget(app(const BuyerShell(), cart, client));
      await tester.pumpAndSettle();
      expect(find.text('Bình An Mart'), findsOneWidget);
      expect(find.text('Tìm sản phẩm, gian hàng'), findsOneWidget);
      expect(find.text('Giảm giá hôm nay'), findsOneWidget);
      expect(find.text('Điện tử'), findsOneWidget);
      expect(requests, contains(containsPair('on_sale', 'true')));
      await tester.drag(find.byType(CustomScrollView), const Offset(0, -630));
      await tester.pumpAndSettle();
      expect(find.text('Bán chạy'), findsOneWidget);
      expect(find.text('Gợi ý hôm nay'), findsOneWidget);
      expect(requests, contains(containsPair('sort_by', 'sold_desc')));
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('Thẻ sản phẩm hiển thị giá, giảm giá, nơi bán và mở sản phẩm', (
    tester,
  ) async {
    await phone(tester);
    final cart = CartState();
    addTearDown(cart.dispose);
    var opened = false;
    await tester.pumpWidget(
      app(
        Scaffold(
          body: SizedBox(
            width: 155,
            height: 246,
            child: ProductCard(
              Product.fromJson(sample),
              onTap: () => opened = true,
            ),
          ),
        ),
        cart,
        MockClient((_) async => reply([])),
      ),
    );
    expect(find.text('Bình giữ nhiệt'), findsOneWidget);
    expect(find.text('-31%'), findsOneWidget);
    expect(find.text('69.000₫'), findsOneWidget);
    expect(find.text('100.000₫'), findsOneWidget);
    expect(find.text('Hà Nội'), findsOneWidget);
    expect(find.text('Giữ tiền đến khi nhận'), findsOneWidget);
    await tester.tap(find.text('Bình giữ nhiệt'));
    expect(opened, true);
  });

  testWidgets(
    'Giỏ tính phí theo gian hàng, cập nhật số lượng và bỏ chọn gian hàng',
    (tester) async {
      await phone(tester);
      final cart = CartState()..add(Product.fromJson(sample), 2);
      addTearDown(cart.dispose);
      await tester.pumpWidget(
        app(
          const CartScreen(),
          cart,
          MockClient(
            (request) async =>
                request.url.path == '/api/orders/cart-availability'
                ? reply([sample['id']])
                : reply([
                    {'shop_id': 2, 'shipping_fee': 20000},
                  ]),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Gian hàng nhà bếp'), findsOneWidget);
      expect(find.text('158.000₫'), findsOneWidget);
      await tester.tap(find.byTooltip('Giảm số lượng'));
      await tester.pumpAndSettle();
      expect(find.text('89.000₫'), findsOneWidget);
      await tester.tap(find.text('Gian hàng nhà bếp'));
      await tester.pumpAndSettle();
      expect(find.text('Chọn sản phẩm để tính phí giao hàng.'), findsOneWidget);
      expect(
        tester
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, 'Mua hàng (0)'),
            )
            .onPressed,
        isNull,
      );
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('MoMo hiển thị mã QR trước khi gửi đơn và gỡ hàng đã mua', (
    tester,
  ) async {
    await phone(tester);
    final cart = CartState()..add(Product.fromJson(sample), 1);
    addTearDown(cart.dispose);
    final paths = <String>[];
    final client = MockClient((request) async {
      paths.add(request.url.path);
      switch (request.url.path) {
        case '/api/orders/shipping-quote':
          return reply([
            {'shop_id': 2, 'shipping_fee': 20000},
          ]);
        case '/api/escrow/mock-qr-payment':
          expect(request.url.queryParameters['amount'], '89000.0');
          expect(request.url.queryParameters['payment_method'], 'MOMO_ESCROW');
          return reply({
            'order_ref': 'ESCROW-1',
            'expires_in_seconds': 300,
            'qr_image_base64':
                'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC'
                'AAAAC0lEQVR42mP8/x8AAwMCAO+jPk0AAAAASUVORK5CYII=',
          });
        case '/api/orders/checkout':
          expect(jsonDecode(request.body), {
            'items': [
              {'product_id': 8, 'quantity': 1},
            ],
            'payment_method': 'MOMO_ESCROW',
            'shipping_address': '12 Tràng Tiền, Hà Nội',
            'phone': '0901234567',
            ...MarketApi.deliveryLocation,
          });
          return reply({
            'orders': [
              {'order_id': 1, 'shop_name': 'Nhà bếp', 'final_amount': 89000},
            ],
          });
        default:
          fail('Đường dẫn ngoài dự kiến: ${request.url.path}');
      }
    });
    await tester.pumpWidget(
      app(CheckoutScreen(cart.lines, fromCart: true), cart, client),
    );
    await tester.pumpAndSettle();
    final fields = find.byType(TextFormField);
    await tester.enterText(fields.at(0), '12 Tràng Tiền, Hà Nội');
    await tester.enterText(fields.at(1), '0901234567');
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('MoMo').last);
    await tester.pumpAndSettle();
    final place = find.widgetWithText(FilledButton, 'Đặt hàng');
    await tester.ensureVisible(place);
    await tester.tap(place);
    await tester.pumpAndSettle();
    expect(find.byType(QrImage), findsOneWidget);
    expect(paths, [
      '/api/orders/shipping-quote',
      '/api/escrow/mock-qr-payment',
    ]);
    await tester.tap(find.text('Xác nhận thanh toán'));
    await tester.pumpAndSettle();
    expect(paths.last, '/api/orders/checkout');
    expect(find.text('Đặt hàng thành công'), findsOneWidget);
    expect(cart.lines, isEmpty);
  });
}
