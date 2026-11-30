import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:binh_an_mart/api_client.dart';
import 'package:binh_an_mart/market_api.dart';
import 'package:binh_an_mart/models.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package_fixture.dart';

const driver = DriverSession(
  token: 'token-demo',
  role: 'Shipper',
  fullName: 'Lê Văn Tài',
);
final server = Uri.parse('http://192.168.1.10:8000');

http.Response reply(Object body, [int status = 200]) => http.Response.bytes(
  utf8.encode(jsonEncode(body)),
  status,
  headers: {'content-type': 'application/json'},
);

void main() {
  test('Chỉ nhận địa chỉ gốc HTTP hoặc HTTPS', () {
    expect(parseServerAddress(' http://192.168.1.10:8000/ '), server);
    expect(parseServerAddress('https://binhan.example'), isNotNull);
    for (final invalid in [
      '192.168.1.10:8000',
      'file:///tmp',
      'http://user@localhost:8000',
      'http://localhost:8000/health',
      'http://localhost:8000?abc',
      'http://localhost:65536',
    ]) {
      expect(parseServerAddress(invalid), isNull);
    }
  });

  test(
    'Kiểm tra /health qua địa chỉ LAN và không gửi thông tin đăng nhập',
    () async {
      final client = MockClient((request) async {
        expect(request.url, server.replace(path: '/health'));
        expect(request.method, 'GET');
        expect(request.headers['authorization'], isNull);
        return reply({'status': 'healthy'});
      });
      await DriverApi(server, client, session: driver).checkHealth();
    },
  );

  test('Từ chối khi /health trả về trạng thái chưa sẵn sàng', () async {
    final client = MockClient((_) async => reply({'status': 'starting'}));
    await expectLater(
      DriverApi(server, client).checkHealth(),
      throwsA(isA<ApiException>()),
    );
  });

  test('Đăng nhập bằng JSON và đọc thông tin tài xế có dấu', () async {
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/api/auth/login');
      expect(jsonDecode(request.body), {
        'email': 'shipper@fastship.vn',
        'password': 'Password123!',
      });
      return reply(driver.toJson());
    });
    final result = await DriverApi(
      server,
      client,
    ).login('shipper@fastship.vn', 'Password123!');
    expect(result.token, driver.token);
    expect(result.fullName, driver.fullName);
  });

  test('Từ chối tài khoản có vai trò khác tài xế', () async {
    final client = MockClient(
      (_) async => reply({...driver.toJson(), 'role': 'Admin'}),
    );
    await expectLater(
      DriverApi(server, client).login('admin@example.vn', 'Password123!'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.message,
          'thông báo',
          contains('tài khoản tài xế'),
        ),
      ),
    );
  });

  test(
    'Giữ thông báo đăng nhập sai và không kích hoạt phiên hết hạn',
    () async {
      const detail = 'Email hoặc mật khẩu không chính xác. Bạn còn 4 lần thử.';
      final client = MockClient((_) async => reply({'detail': detail}, 401));
      final api = DriverApi(
        server,
        client,
        onSessionExpired: () => fail('Không có phiên để xóa'),
      );
      await expectLater(
        api.login('shipper@fastship.vn', 'sai mật khẩu'),
        throwsA(
          isA<ApiException>().having(
            (error) => error.message,
            'chi tiết',
            detail,
          ),
        ),
      );
    },
  );

  test('Gửi bộ lọc và Bearer khi tải danh sách', () async {
    final client = MockClient((request) async {
      expect(request.method, 'GET');
      expect(request.url.path, '/api/shipper/packages');
      expect(request.url.queryParameters, {'status_filter': 'READY_PICKUP'});
      expect(request.headers['authorization'], 'Bearer token-demo');
      return reply([packageJson()]);
    });
    final result = await DriverApi(
      server,
      client,
      session: driver,
    ).packages(PackageFilter.ready);
    expect(result.single.id, 17);
  });

  test('Xử lý 401 khi thao tác với phiên đã hết hạn', () async {
    var expired = false;
    final client = MockClient(
      (_) async => reply({'detail': 'Token expired'}, 401),
    );
    final api = DriverApi(
      server,
      client,
      session: driver,
      onSessionExpired: () => expired = true,
    );
    await expectLater(
      api.packages(PackageFilter.all),
      throwsA(
        isA<ApiException>().having((error) => error.statusCode, 'mã HTTP', 401),
      ),
    );
    expect(expired, isTrue);
  });

  test('Gửi token nguyên vẹn để lấy kiện và đọc kết quả', () async {
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.url.path, '/api/shipper/handshake-pickup');
      expect(request.headers['authorization'], 'Bearer token-demo');
      expect(jsonDecode(request.body), {'qr_token': 'eyJ0b2tlbiI6IHt9fQ=='});
      return reply({'success': true, 'package_id': 17, 'status': 'PICKED_UP'});
    });
    final result = await DriverApi(
      server,
      client,
      session: driver,
    ).pickup('eyJ0b2tlbiI6IHt9fQ==');
    expect(result.packageId, 17);
  });

  test('Đánh dấu cảnh báo tem và dịch chi tiết từ máy chủ', () async {
    final client = MockClient(
      (_) async => reply({
        'detail': 'Anti-Tamper Security Alert: QR token has expired',
      }, 400),
    );
    await expectLater(
      DriverApi(server, client, session: driver).pickup('demo'),
      throwsA(
        isA<ApiException>()
            .having((error) => error.isTamper, 'cảnh báo', isTrue)
            .having(
              (error) => error.message,
              'chi tiết',
              contains('Tem QR đã hết hạn'),
            ),
      ),
    );
  });

  test('Báo thất bại và giao lại qua đúng điểm cuối', () async {
    final paths = <String>[];
    final client = MockClient((request) async {
      expect(request.method, 'POST');
      expect(request.headers['authorization'], 'Bearer token-demo');
      paths.add(request.url.path);
      if (paths.length == 1) {
        expect(jsonDecode(request.body), {
          'package_id': 17,
          'reason': 'CUSTOMER_RESCHEDULED',
          'notes': 'Khách hẹn sáng mai',
        });
      } else {
        expect(request.body, isEmpty);
      }
      return reply({'success': true});
    });
    final api = DriverApi(server, client, session: driver);
    await api.reportFailure(17, 'CUSTOMER_RESCHEDULED', 'Khách hẹn sáng mai');
    await api.reattempt(17);
    expect(paths, [
      '/api/shipper/delivery-failed',
      '/api/shipper/packages/17/reattempt',
    ]);
  });

  for (final failure in [
    const SocketException('Failed host lookup'),
    http.ClientException('Connection refused'),
  ]) {
    test('Báo lỗi Internet ngay và không thử lại khi gặp $failure', () async {
      var attempts = 0;
      final api = DriverApi(
        Uri.parse(defaultServerAddress),
        MockClient((_) async {
          attempts++;
          throw failure;
        }),
      );
      await expectLater(
        api.checkHealth(),
        throwsA(
          isA<ApiException>().having(
            (error) => error.message,
            'kết nối',
            contains('Kiểm tra kết nối Internet'),
          ),
        ),
      );
      expect(attempts, 1);
    });
  }

  testWidgets('Kiểm tra máy chủ chờ được 60 giây để Render khởi động', (
    tester,
  ) async {
    final response = Completer<http.Response>();
    var attempts = 0;
    final events = <bool>[];
    final api = DriverApi(
      Uri.parse(defaultServerAddress),
      MockClient((_) {
        attempts++;
        return response.future;
      }),
      onSlowRequest: events.add,
    );
    final health = api.checkHealth();
    await tester.pump(const Duration(seconds: 60));
    expect(attempts, 1);
    expect(events, [true]);
    response.complete(reply({'status': 'healthy'}));
    await health;
    expect(events, [true, false]);
  });

  testWidgets('GET thử lại một lần sau khi hết thời gian chờ', (tester) async {
    final requests = <http.Request>[];
    final api = MarketApi(
      Uri.parse(defaultServerAddress),
      MockClient((request) async {
        requests.add(request);
        return requests.length == 1
            ? Completer<http.Response>().future
            : reply({'items': []});
      }),
      session: driver,
    );
    final result = api.get('/api/products', query: {'page': '1'});
    await tester.pump(const Duration(seconds: 69));
    expect(requests, hasLength(1));
    await tester.pump(const Duration(seconds: 1));
    expect(await result, {'items': []});
    expect(requests, hasLength(2));
    expect(requests.last.method, 'GET');
    expect(requests.last.url, requests.first.url);
    expect(requests.last.headers['authorization'], 'Bearer token-demo');
  });

  testWidgets('Kiểm tra kết nối báo lỗi sau hai lần hết thời gian chờ', (
    tester,
  ) async {
    var attempts = 0;
    final api = DriverApi(
      Uri.parse(defaultServerAddress),
      MockClient((_) {
        attempts++;
        return Completer<http.Response>().future;
      }),
    );
    final failure = expectLater(
      api.checkHealth(),
      throwsA(
        isA<ApiException>().having(
          (error) => error.message,
          'quá hạn',
          contains('Kiểm tra kết nối Internet'),
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 82));
    await failure;
    expect(attempts, 2);
  });

  testWidgets('Đăng nhập chờ được 60 giây và chỉ gửi một lần', (tester) async {
    final response = Completer<http.Response>();
    var attempts = 0;
    final api = DriverApi(
      Uri.parse(defaultServerAddress),
      MockClient((_) {
        attempts++;
        return response.future;
      }),
    );
    final login = api.login('shipper@fastship.vn', 'Password123!');
    await tester.pump(const Duration(seconds: 60));
    response.complete(reply(driver.toJson()));
    expect((await login).token, driver.token);
    expect(attempts, 1);
  });

  testWidgets('POST hết thời gian chờ không được gửi lại', (tester) async {
    var attempts = 0;
    final api = DriverApi(
      Uri.parse(defaultServerAddress),
      MockClient((_) {
        attempts++;
        return Completer<http.Response>().future;
      }),
      session: driver,
    );
    final failure = expectLater(
      api.pickup('demo'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.message,
          'xác nhận kết quả',
          contains('kiểm tra kết quả trước khi thử lại'),
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 82));
    await failure;
    expect(attempts, 1);
  });
}
