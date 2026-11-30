import 'dart:convert';

typedef Json = Map<String, dynamic>;
List<Json> objects(dynamic value) => (value as List? ?? []).cast<Json>();
String string(Json json, String key, [String fallback = '']) =>
    json[key] as String? ?? fallback;
num number(Json json, String key) => json[key] as num? ?? 0;

class Product {
  Product.fromJson(this.json)
    : id = number(json, 'id').toInt(),
      shopId = number(json, 'shop_id').toInt(),
      name = string(json, 'name'),
      shop = string(
        json,
        'shop_name',
        string(json['shop_info'] as Json? ?? {}, 'shop_name', 'Cửa hàng'),
      ),
      price = number(json, 'price'),
      original = number(json, 'original_price'),
      discount = number(json, 'discount_percent').toInt(),
      stock = number(json, 'stock_quantity').toInt(),
      sold = number(json, 'sold_count').toInt(),
      rating = (json['avg_rating'] ?? json['average_rating'] ?? 0) as num,
      images = _images(json);

  final Json json;
  final int id, shopId, discount, stock, sold;
  final String name, shop;
  final num price, original, rating;
  final List<String> images;
  String? get image => images.firstOrNull;

  static List<String> _images(Json json) {
    final list = json['images_list'];
    if (list is List && list.isNotEmpty) {
      return list.whereType<String>().toList();
    }
    final raw = string(json, 'images').trim();
    if (raw.startsWith('[')) {
      try {
        return (jsonDecode(raw) as List).whereType<String>().toList();
      } on FormatException {
        return [];
      }
    }
    return raw
        .split(',')
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
  }
}

class Purchase {
  Purchase.fromJson(this.json)
    : id = number(json, 'id').toInt(),
      status = string(json, 'status'),
      items = objects(json['items']),
      history = objects(json['status_history']),
      total = number(json, 'final_amount');

  final Json json;
  final int id;
  final String status;
  final List<Json> items, history;
  final num total;
}

const orderTabs = <String, List<String>>{
  'Tất cả': [],
  'Chờ xác nhận': ['PENDING', 'PAID_ESCROW'],
  'Chờ lấy hàng': ['PACKED'],
  'Đang giao': ['IN_TRANSIT', 'DELIVERY_FAILED'],
  'Kiểm tra hàng': ['DELIVERED_VERIFIED'],
  'Hoàn thành': ['COMPLETED'],
  'Khiếu nại': ['DISPUTED'],
  'Đã hủy': ['CANCELLED'],
};

String statusLabel(String status) => switch (status) {
  'PENDING' => 'Chờ xác nhận',
  'PAID_ESCROW' => 'Chờ đóng gói',
  'PACKED' => 'Chờ lấy hàng',
  'IN_TRANSIT' => 'Đang giao hàng',
  'DELIVERY_FAILED' => 'Giao không thành công',
  'DELIVERED_VERIFIED' => 'Đang kiểm tra hàng',
  'COMPLETED' => 'Hoàn thành',
  'DISPUTED' => 'Đang khiếu nại',
  'CANCELLED' => 'Đã hủy',
  _ => 'Đã cập nhật',
};
