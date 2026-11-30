import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import 'models.dart';

class ApiException implements Exception {
  const ApiException(this.message, {this.statusCode, this.isTamper = false});

  final String message;
  final int? statusCode;
  final bool isTamper;
}

const sessionExpired =
    'Phiên đăng nhập đã hết hiệu lực. Vui lòng đăng nhập lại.';

Uri? parseServerAddress(String input) {
  final uri = Uri.tryParse(input.trim());
  if (uri == null ||
      (uri.scheme != 'http' && uri.scheme != 'https') ||
      uri.host.isEmpty ||
      uri.authority.contains('@') ||
      (uri.path.isNotEmpty && uri.path != '/') ||
      uri.hasQuery ||
      uri.hasFragment ||
      uri.port < 1 ||
      uri.port > 65535) {
    return null;
  }
  return uri.replace(path: '');
}

class DriverApi {
  DriverApi(
    this.server,
    this.client, {
    this.session,
    this.onSessionExpired,
    this.timeout = const Duration(seconds: 12),
  });

  final Uri server;
  final http.Client client;
  final DriverSession? session;
  final void Function()? onSessionExpired;
  final Duration timeout;

  Future<void> checkHealth() async {
    final healthy = await request(
      'GET',
      '/health',
      (json) => (json as Map<String, dynamic>)['status'] == 'healthy',
      authenticated: false,
    );
    if (!healthy) {
      throw const ApiException(
        'Máy chủ chưa sẵn sàng. Hãy kiểm tra lại địa chỉ.',
      );
    }
  }

  Future<DriverSession> login(
    String email,
    String password, {
    bool driverOnly = true,
  }) async {
    final session = await request(
      'POST',
      '/api/auth/login',
      (json) => DriverSession.fromJson(json as Map<String, dynamic>),
      authenticated: false,
      body: {'email': email, 'password': password},
    );
    if (driverOnly && session.role != 'Shipper') {
      throw const ApiException('Vui lòng đăng nhập bằng tài khoản tài xế.');
    }
    return session;
  }

  Future<List<DeliveryPackage>> packages(PackageFilter filter) => request(
    'GET',
    '/api/shipper/packages',
    (json) => (json as List<dynamic>)
        .map((item) => DeliveryPackage.fromJson(item as Map<String, dynamic>))
        .toList(),
    query: {'status_filter': filter.code},
  );

  Future<PickupResult> pickup(String token) => request(
    'POST',
    '/api/shipper/handshake-pickup',
    (json) => PickupResult.fromJson(json as Map<String, dynamic>),
    body: {'qr_token': token},
  );

  Future<void> reportFailure(int id, String reason, String notes) => request(
    'POST',
    '/api/shipper/delivery-failed',
    (_) {},
    body: {'package_id': id, 'reason': reason, 'notes': notes},
  );

  Future<void> reattempt(int id) =>
      request('POST', '/api/shipper/packages/$id/reattempt', (_) {});

  Future<T> request<T>(
    String method,
    String path,
    T Function(dynamic) decode, {
    bool authenticated = true,
    Map<String, String>? query,
    Map<String, dynamic>? body,
    http.MultipartFile? file,
  }) async {
    final uri = server.replace(path: path, queryParameters: query);
    final request = file == null
        ? http.Request(method, uri)
        : (http.MultipartRequest(method, uri)..files.add(file));
    request.followRedirects = false;
    request.headers['Accept'] = 'application/json';
    final token = session?.token;
    if (authenticated && token != null) {
      request.headers['Authorization'] = 'Bearer $token';
    }
    if (body != null && request is http.Request) {
      request.headers['Content-Type'] = 'application/json; charset=utf-8';
      request.body = jsonEncode(body);
    }

    try {
      final response = await client
          .send(request)
          .then(http.Response.fromStream)
          .timeout(timeout);
      if (response.statusCode == 401 && authenticated) {
        onSessionExpired?.call();
        throw const ApiException(sessionExpired, statusCode: 401);
      }
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw _responseError(response);
      }
      return decode(jsonDecode(utf8.decode(response.bodyBytes)));
    } on TimeoutException {
      final message = authenticated && method == 'POST'
          ? 'Máy chủ phản hồi chậm. Hãy tải lại danh sách để kiểm tra kết quả trước khi thử lại.'
          : 'Máy chủ phản hồi quá chậm. Hãy kiểm tra Wi-Fi và thử lại.';
      throw ApiException(message);
    } on SocketException {
      throw const ApiException(_connectionMessage);
    } on http.ClientException {
      throw const ApiException(_connectionMessage);
    } on FormatException {
      throw const ApiException(_invalidResponse);
    } on TypeError {
      throw const ApiException(_invalidResponse);
    }
  }
}

const _connectionMessage =
    'Không kết nối được máy chủ. Hãy kiểm tra Wi-Fi và địa chỉ máy chủ.';
const _invalidResponse = 'Máy chủ trả về dữ liệu không hợp lệ.';

ApiException _responseError(http.Response response) {
  String? detail;
  try {
    final body = jsonDecode(utf8.decode(response.bodyBytes));
    if (body is Map && body['detail'] is String) {
      detail = body['detail'] as String;
    }
  } on FormatException {
    // Máy chủ có thể trả trang lỗi thay cho JSON.
  }
  const tamperPrefix = 'Anti-Tamper Security Alert: ';
  final isTamper = detail?.startsWith(tamperPrefix) ?? false;
  String? message;
  if (isTamper) {
    final reason = detail!.substring(tamperPrefix.length);
    final explanation = switch (reason) {
      'Missing token fields' => 'Mã trên tem bị thiếu thông tin.',
      'Invalid cryptographic signature (Tampered Token)' =>
        'Chữ ký của tem không hợp lệ. Tem có thể đã bị sửa.',
      'QR token has expired' => 'Tem QR đã hết hạn.',
      'QR token does not match this order' => 'Mã QR không khớp với đơn hàng.',
      _ when reason.startsWith('Token decoding error:') =>
        'Không đọc được nội dung mã trên tem.',
      _ => 'Không thể xác thực mã tem.',
    };
    message = 'Cảnh báo xác thực tem. $explanation';
  } else if (detail != null && detail.startsWith('Package is in status ')) {
    final code = detail.split("'").elementAtOrNull(1);
    final state = PackageStatus.fromCode(code ?? '');
    message =
        'Kiện đang ở trạng thái “${state.label}”. Chỉ lấy được kiện đang chờ lấy kho.';
  } else if (detail?.startsWith('Access denied: Role ') ?? false) {
    message = 'Tài khoản hiện tại không có quyền thực hiện thao tác này.';
  } else {
    message = switch (detail) {
      'Invalid QR Code payload format' => 'Mã QR không đúng định dạng.',
      'Shop registered on QR token not found' =>
        'Không tìm thấy cửa hàng trên tem QR.',
      'Package record not found in system' =>
        'Không tìm thấy kiện hàng trong hệ thống.',
      'Associated order not found' => 'Không tìm thấy đơn hàng của kiện này.',
      'User account not found' => 'Không tìm thấy tài khoản.',
      'Email is already registered' => 'Email này đã được đăng ký.',
      'Order not found' ||
      'Order not found for this shop' => 'Không tìm thấy đơn hàng.',
      'Origin shop not found' ||
      'Shop not found' => 'Không tìm thấy gian hàng.',
      'Package record missing' => 'Không tìm thấy kiện hàng.',
      'Cart is empty' => 'Giỏ hàng đang trống.',
      'Security Exception: You are not authorized to verify this order' =>
        'Bạn không có quyền xác thực tem của đơn hàng này.',
      'Forbidden' => 'Bạn không có quyền thực hiện thao tác này.',
      final text? when text.startsWith('Invalid role.') =>
        'Vai trò tài khoản không hợp lệ.',
      final text? when text.startsWith('Order status ') =>
        'Trạng thái hiện tại của đơn không cho phép đóng gói.',
      final text? when text.startsWith('Product #') =>
        'Sản phẩm không còn trong danh mục.',
      final text?
          when text.startsWith('CẢNH BÁO AN TOÀN: Tem QR không hợp lệ') =>
        'Cảnh báo xác thực tem. Tem không hợp lệ hoặc đã bị thay đổi.',
      _ => detail,
    };
  }
  return ApiException(
    message ??
        switch (response.statusCode) {
          401 => 'Email hoặc mật khẩu không chính xác.',
          422 => 'Dữ liệu chưa hợp lệ. Vui lòng kiểm tra thông tin đã nhập.',
          _ => 'Máy chủ không thực hiện được yêu cầu. Vui lòng thử lại.',
        },
    statusCode: response.statusCode,
    isTamper: isTamper,
  );
}
