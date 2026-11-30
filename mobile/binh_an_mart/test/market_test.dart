import 'dart:convert';

import 'package:binh_an_mart/api_client.dart';
import 'package:binh_an_mart/cart_state.dart';
import 'package:binh_an_mart/market_api.dart';
import 'package:binh_an_mart/market_models.dart';
import 'package:binh_an_mart/models.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

final sample = <String, dynamic>{
  'id': 8,
  'shop_id': 2,
  'name': 'Bình giữ nhiệt',
  'shop_name': 'Gian hàng nhà bếp',
  'price': 69000.0,
  'original_price': 100000,
  'discount_percent': 31,
  'stock_quantity': 4,
  'sold_count': 24,
  'avg_rating': 4.8,
  'shop_location': 'Hà Nội',
};

http.Response reply(Object data, [int status = 200]) => http.Response(
  jsonEncode(data),
  status,
  headers: {'content-type': 'application/json; charset=utf-8'},
);

void main() {
  final server = Uri.parse('http://192.168.0.10:8000');

  test(
    'Phân tích sản phẩm từ trang tìm kiếm, chi tiết và danh sách của gian hàng',
    () {
      final listing = Product.fromJson({
        ...sample,
        'images_list': ['/static/catalog/binh.jpg'],
      });
      final detail = Product.fromJson({
        ...sample,
        'shop_name': null,
        'shop_info': {'shop_name': 'Nhà bếp'},
        'avg_rating': null,
        'average_rating': 4.9,
        'images': '["/static/catalog/binh.jpg"]',
      });
      expect(listing.discount, 31);
      expect(listing.rating, 4.8);
      expect(detail.rating, 4.9);
      expect(detail.shop, 'Nhà bếp');
      expect(detail.image, listing.image);
      expect(Product.fromJson({...sample, 'images': '/a.png, /b.png'}).images, [
        '/a.png',
        '/b.png',
      ]);
      expect(Product.fromJson({...sample, 'images': '[hỏng]'}).images, isEmpty);
      final order = Purchase.fromJson({
        'id': 32,
        'status': 'DELIVERED_VERIFIED',
        'final_amount': 89000,
        'items': [
          {'product_id': 8, 'quantity': 1},
        ],
      });
      expect(order.items.single['product_id'], 8);
      expect(order.history, isEmpty);
      expect(orderTabs['Kiểm tra hàng'], contains(order.status));
    },
  );

  test('Giỏ nhóm theo gian hàng, giới hạn tồn và chỉ gỡ số lượng đã mua', () {
    final cart = CartState();
    addTearDown(cart.dispose);
    final product = Product.fromJson(sample);
    final other = Product.fromJson({...sample, 'id': 12, 'shop_id': 5});
    cart.add(product, 2);
    cart.add(product, 10);
    cart.add(other, 2);
    expect(cart.count, 6);
    expect(cart.shops.keys, [2, 5]);
    cart.select(cart.shops[5]!, false);
    final ordered = CartLine(cart.selected.single.product, 3);
    expect(subtotal(cart.selected), 276000);
    cart.purchased([ordered]);
    expect(cart.lines.map((line) => line.quantity), [1, 2]);
    expect(cart.selected.single.toOrder(), {'product_id': 8, 'quantity': 1});
    final restored = CartLine.fromJson(cart.lines.last.toJson());
    expect(restored.selected, false);
    expect(restored.product.id, 12);
    cart.quantity(product.id, 0);
    expect(cart.selected, isEmpty);
  });

  test(
    'Khám phá gửi bộ lọc, phân trang và dùng ảnh tương đối của máy chủ',
    () async {
      final api = MarketApi(
        server,
        MockClient((request) async {
          expect(request.url.path, '/api/discovery/products');
          expect(request.url.queryParameters, containsPair('page', '2'));
          expect(request.url.queryParameters, containsPair('on_sale', 'true'));
          expect(request.headers['authorization'], isNull);
          return reply([sample]);
        }),
      );
      expect(
        (await api.products({'on_sale': 'true'}, 2, 20)).single.name,
        'Bình giữ nhiệt',
      );
      expect(
        api.imageUrl('/static/catalog/binh.jpg').toString(),
        '$server/static/catalog/binh.jpg',
      );
    },
  );

  test(
    'Báo giá gửi mã sản phẩm duy nhất và ánh xạ phí theo gian hàng',
    () async {
      final api = MarketApi(
        server,
        MockClient((request) async {
          expect(request.url.path, '/api/orders/shipping-quote');
          expect(request.method, 'POST');
          expect(jsonDecode(request.body), {
            'product_ids': [8, 12],
            ...MarketApi.deliveryLocation,
          });
          return reply([
            {'shop_id': 2, 'shipping_fee': 20000},
            {'shop_id': 5, 'shipping_fee': 50000},
          ]);
        }),
      );
      expect(await api.quote([8, 12, 8]), {2: 20000, 5: 50000});
    },
  );

  test(
    'Hết phiên gọi xử lý 401 và lỗi nghiệp vụ giữ nội dung tiếng Việt',
    () async {
      var expired = 0;
      final api = MarketApi(
        server,
        MockClient((request) async {
          expect(request.headers['authorization'], 'Bearer token');
          return request.url.path == '/api/buyer/orders'
              ? reply({'detail': 'Hết phiên'}, 401)
              : reply({'detail': 'Sản phẩm vừa hết hàng'}, 409);
        }),
        session: const DriverSession(
          token: 'token',
          role: 'Buyer',
          fullName: 'Hà',
        ),
        onSessionExpired: () => expired++,
      );
      await expectLater(
        api.orders('/api/buyer/orders'),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'HTTP', 401)),
      );
      expect(expired, 1);
      await expectLater(
        api.post('/api/orders/checkout', {}),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'chi tiết',
            'Sản phẩm vừa hết hàng',
          ),
        ),
      );
    },
  );
}
