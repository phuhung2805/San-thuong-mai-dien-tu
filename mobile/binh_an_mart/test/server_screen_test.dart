import 'dart:async';

import 'package:binh_an_mart/api_client.dart';
import 'package:binh_an_mart/ui/server_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('Điền địa chỉ mặc định và hiển thị trạng thái đang khởi động', (
    tester,
  ) async {
    final response = Completer<void>();
    Uri? checked;
    await tester.pumpWidget(
      MaterialApp(
        home: ServerScreen(
          onCheck: (server) {
            checked = server;
            return response.future;
          },
          onSave: (_) async {},
        ),
      ),
    );
    final field = find.byType(TextFormField);
    expect(
      tester.widget<TextFormField>(field).controller!.text,
      defaultServerAddress,
    );
    await tester.tap(find.text('Kiểm tra kết nối'));
    await tester.pump();
    expect(checked, Uri.parse(defaultServerAddress));
    expect(find.text(serverStarting), findsOneWidget);

    response.complete();
    await tester.pump();
    expect(find.text(serverStarting), findsNothing);
    expect(find.text('Đã kết nối. Máy chủ sẵn sàng.'), findsOneWidget);
  });

  testWidgets('Giữ địa chỉ LAN đã lưu và cho phép chọn lại máy chủ mặc định', (
    tester,
  ) async {
    final lan = Uri.parse('http://192.168.1.10:8000');
    Uri? saved;
    await tester.pumpWidget(
      MaterialApp(
        home: ServerScreen(
          current: lan,
          onCheck: (_) async {},
          onSave: (server) async => saved = server,
        ),
      ),
    );
    final field = find.byType(TextFormField);
    expect(
      tester.widget<TextFormField>(field).controller!.text,
      lan.toString(),
    );
    await tester.tap(find.text('Dùng máy chủ mặc định'));
    await tester.pump();
    expect(
      tester.widget<TextFormField>(field).controller!.text,
      defaultServerAddress,
    );
    await tester.tap(find.text('Lưu địa chỉ'));
    await tester.pumpAndSettle();
    expect(saved, Uri.parse(defaultServerAddress));
  });
}
