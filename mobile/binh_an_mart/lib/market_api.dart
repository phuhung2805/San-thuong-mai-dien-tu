import 'package:http/http.dart' as http;

import 'api_client.dart';
import 'market_models.dart';

class MarketApi extends DriverApi {
  MarketApi(
    super.server,
    super.client, {
    super.session,
    super.onSessionExpired,
    super.onSlowRequest,
  });

  static const location = {'buyer_lat': '21.0360', 'buyer_lon': '105.7950'};
  static const deliveryLocation = {
    'buyer_latitude': 21.0360,
    'buyer_longitude': 105.7950,
  };

  Uri? imageUrl(String? path) {
    if (path == null || path.isEmpty) return null;
    final url = server.resolve(path);
    return ['http', 'https'].contains(url.scheme) ? url : null;
  }

  Future<Json> get(
    String path, {
    Map<String, String>? query,
    bool auth = true,
  }) => request(
    'GET',
    path,
    (data) => data as Json,
    query: query,
    authenticated: auth,
  );

  Future<List<Json>> list(
    String path, {
    Map<String, String>? query,
    bool auth = true,
  }) => request('GET', path, objects, query: query, authenticated: auth);

  Future<Json> post(String path, [Json? body, bool auth = true]) => request(
    'POST',
    path,
    (data) => data as Json,
    body: body,
    authenticated: auth,
  );

  Future<List<Product>> products(
    Map<String, String> filters,
    int page,
    int limit,
  ) async => (await list(
    '/api/discovery/products',
    auth: false,
    query: {...location, ...filters, 'page': '$page', 'limit': '$limit'},
  )).map(Product.fromJson).toList();

  Future<Product> product(int id) async => Product.fromJson(
    await get('/api/discovery/products/$id', query: location, auth: false),
  );

  Future<List<Purchase>> orders(String path) async =>
      (await list(path)).map(Purchase.fromJson).toList();

  Future<Map<int, num>> quote(Iterable<int> productIds) => request(
    'POST',
    '/api/orders/shipping-quote',
    (data) => {
      for (final row in objects(data))
        number(row, 'shop_id').toInt(): number(row, 'shipping_fee'),
    },
    authenticated: false,
    body: {'product_ids': productIds.toSet().toList(), ...deliveryLocation},
  );

  Future<String> upload(String path, String imagePath) async {
    final file = await http.MultipartFile.fromPath('file', imagePath);
    return request(
      'POST',
      path,
      (data) => (data as Json)['url'] as String,
      file: file,
    );
  }
}
