import 'package:binh_an_mart/models.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package_fixture.dart';

void main() {
  test('Đọc kiện chờ lấy kho, địa chỉ đã che và số tiền thu hộ', () {
    final package = DeliveryPackage.fromJson(packageJson());
    expect(package.id, 17);
    expect(package.orderId, 208);
    expect(package.shopName, 'Bình An Mart');
    expect(package.shopAddress, '20 Nguyễn Trãi');
    expect(package.deliveryAddress, '***, Quận 5');
    expect(package.maskedPhone, '09*****123');
    expect(package.status, PackageStatus.ready);
    expect(package.orderStatus, 'PACKED');
    expect(package.codAmount, 125000);
    expect(package.failureLabel, isNull);
    expect(package.createdAt, DateTime(2026, 11, 30, 7));
    expect(package.verifiedAt, isNull);
  });

  test('Đọc kiện thất bại và nhận diện phương thức đã thanh toán', () {
    final package = DeliveryPackage.fromJson({
      ...packageJson(),
      'package_status': 'DELIVERY_FAILED',
      'failed_reason': 'NOT_REACHABLE',
      'payment_method': 'ESCROW',
      'verified_at': '2026-11-30T08:00:00Z',
    });
    expect(package.status, PackageStatus.failed);
    expect(package.failureLabel, 'Không liên lạc được với khách');
    expect(package.codAmount, isNull);
    expect(package.verifiedAt, DateTime.utc(2026, 11, 30, 8));
  });

  test('Thu hộ 0 đồng vẫn là COD', () {
    final package = DeliveryPackage.fromJson({
      ...packageJson(),
      'final_amount': 0,
    });
    expect(package.codAmount, 0);
  });

  test('Ánh xạ trạng thái kiện và giữ tương thích với trạng thái mới', () {
    expect(PackageStatus.fromCode('PICKED_UP'), PackageStatus.transit);
    expect(PackageStatus.fromCode('DELIVERED'), PackageStatus.delivered);
    expect(PackageStatus.fromCode('CANCELLED'), PackageStatus.cancelled);
    expect(PackageStatus.fromCode('NEW_STATE'), PackageStatus.unknown);
  });
}
