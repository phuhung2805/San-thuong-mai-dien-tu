import 'package:binh_an_mart/api_client.dart';
import 'package:binh_an_mart/main.dart';
import 'package:binh_an_mart/ui/login_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets(
    'Màn hình đăng nhập xác thực, gửi thông tin và hiện lỗi ở 360 dp',
    (tester) async {
      await tester.binding.setSurfaceSize(const Size(360, 720));
      addTearDown(() => tester.binding.setSurfaceSize(null));
      (String, String)? credentials;
      var openedSettings = false;
      await tester.pumpWidget(
        MaterialApp(
          theme: driverTheme(),
          locale: const Locale('vi', 'VN'),
          supportedLocales: const [Locale('vi', 'VN')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: LoginScreen(
            server: Uri.parse('http://192.168.1.10:8000'),
            onSettings: () => openedSettings = true,
            onLogin: (email, password) async {
              credentials = (email, password);
              throw const ApiException(
                'Vui lòng đăng nhập bằng tài khoản tài xế.',
              );
            },
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Bình An Mart'), findsOneWidget);
      await tester.tap(find.byTooltip('Cài đặt máy chủ'));
      expect(openedSettings, isTrue);

      final submit = find.widgetWithText(FilledButton, 'Đăng nhập');
      await tester.tap(submit);
      await tester.pumpAndSettle();
      expect(find.text('Vui lòng nhập email hợp lệ.'), findsOneWidget);
      expect(find.text('Vui lòng nhập mật khẩu.'), findsOneWidget);
      expect(credentials, isNull);

      final fields = find.byType(TextFormField);
      await tester.enterText(fields.at(0), ' shipper@fastship.vn ');
      await tester.enterText(fields.at(1), 'Password123!');
      await tester.tap(find.byTooltip('Hiện mật khẩu'));
      await tester.pumpAndSettle();
      expect(
        tester
            .widget<EditableText>(find.byType(EditableText).at(1))
            .obscureText,
        isFalse,
      );
      await tester.ensureVisible(submit);
      await tester.tap(submit);
      await tester.pumpAndSettle();
      expect(credentials, ('shipper@fastship.vn', 'Password123!'));
      expect(
        find.text('Vui lòng đăng nhập bằng tài khoản tài xế.'),
        findsOneWidget,
      );
      expect(tester.takeException(), isNull);
    },
  );
}
