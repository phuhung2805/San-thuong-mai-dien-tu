enum PackageFilter {
  all('ALL', 'Tất cả'),
  ready('READY_PICKUP', 'Chờ lấy kho'),
  transit('IN_TRANSIT', 'Đang giao'),
  delivered('DELIVERED', 'Đã giao'),
  failed('FAILED', 'Thất bại');

  const PackageFilter(this.code, this.label);
  final String code;
  final String label;
}

enum PackageStatus {
  ready('Chờ lấy kho'),
  transit('Đang giao'),
  delivered('Đã giao'),
  failed('Thất bại'),
  cancelled('Đã hủy'),
  tampered('Tem không hợp lệ'),
  unknown('Chưa xác định');

  const PackageStatus(this.label);
  final String label;

  static PackageStatus fromCode(String code) => switch (code) {
    'CREATED' => ready,
    'PICKED_UP' => transit,
    'DELIVERED' => delivered,
    'DELIVERY_FAILED' => failed,
    'CANCELLED' => cancelled,
    'TAMPERED' => tampered,
    _ => unknown,
  };
}

const failureReasons = {
  'NOT_REACHABLE': 'Không liên lạc được với khách',
  'CUSTOMER_RESCHEDULED': 'Khách hẹn giao vào ngày khác',
  'WRONG_ADDRESS': 'Sai hoặc không tìm thấy địa chỉ',
  'CUSTOMER_REJECTED': 'Khách từ chối nhận hàng',
};

class DeliveryPackage {
  const DeliveryPackage({
    required this.id,
    required this.orderId,
    required this.shopName,
    required this.shopAddress,
    required this.deliveryAddress,
    required this.maskedPhone,
    required this.status,
    required this.orderStatus,
    required this.failedReason,
    required this.finalAmount,
    required this.paymentMethod,
    required this.createdAt,
    required this.verifiedAt,
  });

  factory DeliveryPackage.fromJson(Map<String, dynamic> json) =>
      DeliveryPackage(
        id: json['package_id'] as int,
        orderId: json['order_id'] as int,
        shopName: json['shop_name'] as String,
        shopAddress: json['shop_address'] as String? ?? '',
        deliveryAddress: json['delivery_address'] as String? ?? '',
        maskedPhone: json['masked_phone'] as String? ?? '',
        status: PackageStatus.fromCode(json['package_status'] as String),
        orderStatus: json['order_status'] as String,
        failedReason: json['failed_reason'] as String?,
        finalAmount: json['final_amount'] as num,
        paymentMethod: json['payment_method'] as String,
        createdAt: DateTime.parse(json['created_at'] as String),
        verifiedAt: json['verified_at'] == null
            ? null
            : DateTime.parse(json['verified_at'] as String),
      );

  final int id;
  final int orderId;
  final String shopName;
  final String shopAddress;
  final String deliveryAddress;
  final String maskedPhone;
  final PackageStatus status;
  final String orderStatus;
  final String? failedReason;
  final num finalAmount;
  final String paymentMethod;
  final DateTime createdAt;
  final DateTime? verifiedAt;

  num? get codAmount => paymentMethod == 'COD' ? finalAmount : null;

  String? get failureLabel => failureReasons[failedReason] ?? failedReason;
}

class DriverSession {
  const DriverSession({
    required this.token,
    required this.role,
    required this.fullName,
    this.userId = 0,
  });

  factory DriverSession.fromJson(Map<String, dynamic> json) => DriverSession(
    token: json['access_token'] as String,
    role: json['role'] as String,
    userId: int.tryParse(json['user_id'].toString()) ?? 0,
    fullName: json['full_name'] as String,
  );

  final String token;
  final String role;
  final String fullName;
  final int userId;

  Map<String, String> toJson() => {
    'access_token': token,
    'role': role,
    'full_name': fullName,
    'user_id': userId.toString(),
  };
}

class PickupResult {
  const PickupResult(this.packageId);

  factory PickupResult.fromJson(Map<String, dynamic> json) =>
      PickupResult(json['package_id'] as int);

  final int packageId;
}
