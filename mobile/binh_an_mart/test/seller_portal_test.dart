import 'dart:convert';

import 'package:binh_an_mart/cart_state.dart';
import 'package:binh_an_mart/main.dart';
import 'package:binh_an_mart/market_api.dart';
import 'package:binh_an_mart/market_models.dart';
import 'package:binh_an_mart/market_scope.dart';
import 'package:binh_an_mart/models.dart';
import 'package:binh_an_mart/ui/cart_checkout.dart';
import 'package:binh_an_mart/ui/catalog.dart';
import 'package:binh_an_mart/ui/market_widgets.dart';
import 'package:binh_an_mart/ui/seller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';

import 'market_test.dart' show reply, sample;

const _session = DriverSession(
  token: 'shop-token',
  userId: 3,
  fullName: 'Gian hàng',
  role: 'Shop',
);

Future<void> showApp(
  WidgetTester tester,
  Widget screen,
  MockClient client, {
  CartState? cart,
}) async {
  cart ??= CartState();
  final state = cart;
  addTearDown(state.dispose);
  addTearDown(client.close);
  final api = MarketApi(
    Uri.parse('http://localhost:8000'),
    client,
    session: _session,
  );
  await tester.pumpWidget(
    MaterialApp(
      theme: driverTheme(),
      builder: (_, child) => MarketScope(
        api: api,
        session: _session,
        cart: state,
        login: () async => false,
        register: (_) async {},
        changePassword: (_, _) async {},
        logout: () {},
        settings: () {},
        child: child!,
      ),
      home: screen,
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> tap(WidgetTester tester, Finder target) async {
  await tester.ensureVisible(target);
  await tester.tap(target);
  await tester.pumpAndSettle();
}

Json profile(String status, [String? reason]) => {
  'shop_name': 'Gian hàng Việt',
  'address': 'Hà Nội',
  'status': status,
  'reject_reason': reason,
};

const stats = {'released_revenue': 123000, 'held_escrow': 456000};

void main() {
  testWidgets('Trang công khai hiện logo và mô tả gian hàng', (tester) async {
    await showApp(
      tester,
      const CatalogPage(shopId: 2),
      MockClient((request) async {
        expect(request.headers['authorization'], isNull);
        return switch (request.url.path) {
          '/api/discovery/shops/2' => reply({
            'shop_name': 'Gian hàng Việt',
            'description': 'Hàng thủ công từ Hà Nội',
            'logo': '/static/uploads/logo.png',
          }),
          '/api/discovery/products' => reply([]),
          _ => throw StateError('Unexpected request ${request.url}'),
        };
      }),
    );
    expect(find.text('Hàng thủ công từ Hà Nội'), findsOneWidget);
    expect(
      tester.widget<MarketImage>(find.byType(MarketImage)).path,
      '/static/uploads/logo.png',
    );
  });

  for (final status in ['PENDING', 'SUSPENDED']) {
    testWidgets('Tổng quan $status có trạng thái và số liệu ký quỹ', (
      tester,
    ) async {
      await showApp(
        tester,
        const SellerScreen(),
        MockClient((request) async {
          expect(request.headers['authorization'], 'Bearer shop-token');
          return switch (request.url.path) {
            '/api/shop/profile' => reply(
              profile(status, status == 'SUSPENDED' ? 'Thiếu giấy tờ' : null),
            ),
            '/api/shop/products' => reply([]),
            '/api/shop/stats' => reply(stats),
            _ => throw StateError('Unexpected request ${request.url}'),
          };
        }),
      );
      if (status == 'PENDING') {
        expect(find.text('Gian hàng đang chờ duyệt'), findsOneWidget);
      } else {
        expect(find.text('Gian hàng đã bị tạm ngưng'), findsOneWidget);
        expect(find.text('Thiếu giấy tờ'), findsOneWidget);
      }
      expect(find.text('123.000₫'), findsOneWidget);
      expect(find.text('456.000₫'), findsOneWidget);
      expect(find.text('Gửi lại hồ sơ'), findsNothing);
    });
  }

  testWidgets('Hồ sơ bị từ chối hiện lý do và gửi lại được', (tester) async {
    var resubmissions = 0;
    await showApp(
      tester,
      const SellerScreen(),
      MockClient((request) async {
        switch (request.url.path) {
          case '/api/shop/profile':
            return reply(
              resubmissions == 0
                  ? profile('REJECTED', 'Thiếu giấy tờ')
                  : profile('PENDING'),
            );
          case '/api/shop/profile/resubmit':
            expect(request.method, 'POST');
            expect(request.headers['authorization'], 'Bearer shop-token');
            resubmissions++;
            return reply(profile('PENDING'));
          case '/api/shop/products':
            return reply([]);
          case '/api/shop/stats':
            return reply(stats);
          default:
            throw StateError('Unexpected request ${request.url}');
        }
      }),
    );
    expect(find.text('Hồ sơ gian hàng đã bị từ chối'), findsOneWidget);
    expect(find.text('Thiếu giấy tờ'), findsOneWidget);
    await tap(tester, find.text('Gửi lại hồ sơ'));
    expect(resubmissions, 1);
    expect(find.text('Gian hàng đang chờ duyệt'), findsOneWidget);
    expect(find.text('Thiếu giấy tờ'), findsNothing);
    expect(find.text('Gửi lại hồ sơ'), findsNothing);
  });

  testWidgets('Chọn trạng thái đơn, xác nhận và từ chối kèm lý do', (
    tester,
  ) async {
    var confirmed = false;
    var cancelled = false;
    String? group;
    await showApp(
      tester,
      const SellerScreen(),
      MockClient((request) async {
        switch (request.url.path) {
          case '/api/shop/profile':
            return reply(profile('ACTIVE'));
          case '/api/shop/stats':
            return reply(stats);
          case '/api/shop/products':
            return reply([]);
          case '/api/shop/orders':
            group = request.url.queryParameters['status'];
            return reply([
              if (group == null ||
                  (group == 'awaiting_confirmation' && !confirmed) ||
                  (group == 'awaiting_packing' && confirmed && !cancelled) ||
                  (group == 'cancelled' && cancelled))
                {
                  'id': 44,
                  'status': cancelled ? 'CANCELLED' : 'PAID_ESCROW',
                  'final_amount': 110000,
                  'created_at': '2026-12-01T08:00:00',
                  'confirmed_at': confirmed ? '2026-12-01T08:02:00' : null,
                },
            ]);
          case '/api/shop/orders/44/confirm':
            expect(request.method, 'POST');
            confirmed = true;
            return reply({'order_id': 44});
          case '/api/shop/orders/44/reject':
            expect(request.method, 'POST');
            expect(jsonDecode(request.body), {'reason': 'Không đủ hàng'});
            cancelled = true;
            return reply({'order_id': 44});
          default:
            throw StateError('Unexpected request ${request.url}');
        }
      }),
    );
    await tap(tester, find.text('Đơn hàng'));
    await tap(tester, find.text('Tất cả'));
    await tap(tester, find.text('Chờ xác nhận').last);
    expect(group, 'awaiting_confirmation');
    expect(find.text('Đóng gói & xuất QR'), findsNothing);
    await tap(tester, find.text('Xác nhận đơn'));
    expect(confirmed, isTrue);
    await tap(tester, find.text('Chờ xác nhận'));
    await tap(tester, find.text('Chờ đóng gói').last);
    expect(group, 'awaiting_packing');
    expect(find.text('Đóng gói & xuất QR'), findsOneWidget);
    await tap(tester, find.text('Từ chối đơn'));
    await tester.enterText(find.byType(TextFormField), 'Không đủ hàng');
    await tap(tester, find.text('Lưu'));
    expect(cancelled, isTrue);
    expect(find.text('Chưa có đơn hàng.'), findsOneWidget);
  });

  testWidgets('Ẩn, hiện và điều chỉnh tồn theo phân loại', (tester) async {
    var stock = 4;
    var visible = true;
    await showApp(
      tester,
      const SellerScreen(),
      MockClient((request) async {
        switch (request.url.path) {
          case '/api/shop/profile':
            return reply(profile('ACTIVE'));
          case '/api/shop/stats':
            return reply(stats);
          case '/api/shop/products':
            if (request.url.queryParameters['low_stock_only'] == 'true') {
              return reply([]);
            }
            return reply([
              {
                ...sample,
                'is_visible': visible,
                'stock_quantity': stock,
                'variants': [
                  {
                    'id': 91,
                    'name': 'Xanh',
                    'stock': stock,
                    'price': 69000,
                    'sku': 'BLUE',
                  },
                ],
              },
            ]);
          case '/api/shop/products/8/stock':
            expect(request.method, 'PATCH');
            expect(jsonDecode(request.body), {'variant_id': 91, 'delta': -2});
            stock -= 2;
            return reply({});
          case '/api/shop/products/8/visibility':
            expect(request.method, 'PATCH');
            expect(jsonDecode(request.body), {'is_visible': !visible});
            visible = !visible;
            return reply({});
          default:
            throw StateError('Unexpected request ${request.url}');
        }
      }),
    );
    await tap(tester, find.text('Sản phẩm'));
    final menu = find.byTooltip('Quản lý Bình giữ nhiệt');
    await tap(tester, menu);
    await tap(tester, find.text('Ẩn sản phẩm'));
    expect(visible, isFalse);
    expect(find.textContaining('Đang ẩn'), findsOneWidget);
    await tap(tester, menu);
    await tap(tester, find.text('Hiện sản phẩm'));
    expect(find.textContaining('Đang hiển thị'), findsOneWidget);
    await tap(tester, menu);
    await tap(tester, find.text('Điều chỉnh tồn kho'));
    await tap(tester, find.text('Xanh · Tồn kho 4'));
    await tester.enterText(find.byType(TextFormField), '-2');
    await tap(tester, find.text('Lưu'));
    expect(find.textContaining('Tồn kho: 2'), findsOneWidget);
  });

  testWidgets('Giỏ hàng bỏ sản phẩm của gian hàng ngừng bán', (tester) async {
    final cart = CartState()..add(Product.fromJson(sample), 2);
    await showApp(
      tester,
      const CartScreen(),
      MockClient((request) async {
        expect(request.url.path, '/api/orders/cart-availability');
        expect(jsonDecode(request.body), {
          'product_ids': [8],
        });
        return reply([]);
      }),
      cart: cart,
    );
    expect(find.text('Giỏ hàng đang trống.'), findsOneWidget);
    expect(cart.lines, isEmpty);
  });
}
