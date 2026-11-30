import 'dart:convert';

import 'package:binh_an_mart/api_client.dart';
import 'package:binh_an_mart/main.dart';
import 'package:binh_an_mart/models.dart';
import 'package:binh_an_mart/ui/packages_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package_fixture.dart';

void main() {
  for (final width in [360.0, 412.0]) {
    testWidgets('Lọc kiện và hiển thị thao tác giao hàng ở $width dp', (
      tester,
    ) async {
      await tester.binding.setSurfaceSize(Size(width, 800));
      addTearDown(() => tester.binding.setSurfaceSize(null));

      final filters = <String>[];
      final client = MockClient((request) async {
        final filter = request.url.queryParameters['status_filter']!;
        filters.add(filter);
        return http.Response.bytes(
          utf8.encode(
            jsonEncode([
              {
                ...packageJson(),
                if (filter == 'IN_TRANSIT') ...{
                  'package_status': 'PICKED_UP',
                  'delivery_address': '123 Nguyễn Văn Linh, Phường Tân Thuận',
                  'payment_method': 'ESCROW',
                },
              },
            ]),
          ),
          200,
        );
      });
      addTearDown(client.close);

      await tester.pumpWidget(
        MaterialApp(
          theme: driverTheme(),
          locale: const Locale('vi', 'VN'),
          supportedLocales: const [Locale('vi', 'VN')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: PackagesScreen(
            api: DriverApi(
              Uri.parse('http://192.168.1.10:8000'),
              client,
              session: const DriverSession(
                token: 'demo',
                role: 'Shipper',
                fullName: 'Lê Văn Tài',
              ),
            ),
            onSettings: () {},
            onLogout: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Kiện #17 · Đơn #208'), findsOneWidget);
      expect(find.textContaining('***, Quận 5'), findsOneWidget);
      expect(find.textContaining('09*****123'), findsOneWidget);
      expect(find.textContaining('Thu hộ COD'), findsOneWidget);
      expect(find.text('Quét lấy hàng'), findsOneWidget);

      await tester.tap(find.widgetWithText(ChoiceChip, 'Đang giao'));
      await tester.pumpAndSettle();
      expect(filters, ['ALL', 'IN_TRANSIT']);
      expect(find.textContaining('123 Nguyễn Văn Linh'), findsOneWidget);
      expect(find.text('Đã thanh toán qua sàn'), findsOneWidget);
      expect(find.text('Quét lấy hàng'), findsNothing);
      expect(find.text('Chỉ đường'), findsOneWidget);
      expect(find.text('Chờ khách quét tem nhận hàng'), findsOneWidget);

      final report = find.text('Báo giao thất bại');
      await tester.ensureVisible(report);
      await tester.tap(report);
      await tester.pumpAndSettle();
      expect(find.text('Ghi chú (không bắt buộc)'), findsOneWidget);
      expect(find.text('Gửi báo cáo'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }
}
