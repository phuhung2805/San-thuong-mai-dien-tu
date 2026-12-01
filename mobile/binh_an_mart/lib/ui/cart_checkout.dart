import 'dart:convert';

import 'package:flutter/material.dart';

import '../api_client.dart';
import '../cart_state.dart';
import '../device_store.dart';
import '../market_api.dart';
import '../market_models.dart';
import '../market_scope.dart';
import 'buyer_orders.dart';
import 'market_widgets.dart';

Future<void> startCheckout(
  BuildContext context,
  List<CartLine> lines, {
  bool fromCart = false,
}) async {
  final scope = MarketScope.of(context);
  if (scope.session?.role != 'Buyer' && !await scope.login()) return;
  if (!context.mounted) return;
  await openPage<void>(context, CheckoutScreen(lines, fromCart: fromCart));
}

class CartScreen extends StatefulWidget {
  const CartScreen({super.key});

  @override
  State<CartScreen> createState() => _CartScreenState();
}

class _CartScreenState extends State<CartScreen> {
  Future<bool> _checkAvailability(MarketScope scope) async {
    final ids = scope.cart.lines.map((line) => line.product.id).toSet();
    if (ids.isEmpty) return true;
    final available = await scope.api!.request(
      'POST',
      '/api/orders/cart-availability',
      (data) => (data as List).cast<int>().toSet(),
      body: {'product_ids': ids.toList()},
      authenticated: false,
    );
    if (mounted) scope.cart.removeUnavailable(ids, available);
    return true;
  }

  @override
  Widget build(BuildContext context) {
    final scope = MarketScope.of(context);
    final cart = scope.cart;
    return Scaffold(
      appBar: AppBar(title: const Text('Giỏ hàng')),
      body: ResourcePage<bool>(
        load: () => _checkAvailability(scope),
        builder: (_, _) => ListenableBuilder(
          listenable: cart,
          builder: (_, _) {
            if (cart.lines.isEmpty) {
              return const EmptyPanel(
                'Giỏ hàng đang trống.',
                icon: Icons.shopping_cart_outlined,
              );
            }
            final selected = cart.selected;
            final api = MarketScope.of(context).api!;
            return Column(
              children: [
                Expanded(
                  child: ListView(
                    padding: const EdgeInsets.all(10),
                    children: [
                      for (final shop in cart.shops.values)
                        Card(
                          child: Column(
                            children: [
                              CheckboxListTile(
                                title: Text(
                                  shop.first.product.shop,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                  ),
                                ),
                                secondary: const Icon(
                                  Icons.storefront_outlined,
                                  color: forest,
                                ),
                                value: shop.every((line) => line.selected)
                                    ? true
                                    : shop.any((line) => line.selected)
                                    ? null
                                    : false,
                                tristate: true,
                                onChanged: (_) => cart.select(
                                  shop,
                                  !shop.every((line) => line.selected),
                                ),
                              ),
                              for (final line in shop) _CartItem(cart, line),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
                SafeArea(
                  top: false,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(12, 4, 12, 8),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        CheckboxListTile(
                          contentPadding: EdgeInsets.zero,
                          controlAffinity: ListTileControlAffinity.leading,
                          title: const Text('Chọn tất cả'),
                          value: selected.length == cart.lines.length,
                          onChanged: (checked) =>
                              cart.select(cart.lines, checked ?? false),
                        ),
                        if (selected.isEmpty)
                          const Text('Chọn sản phẩm để tính phí giao hàng.')
                        else
                          ResourcePage<Map<int, num>>(
                            key: ValueKey(
                              selected.map((line) => line.product.id).join(','),
                            ),
                            load: () => api.quote(
                              selected.map((line) => line.product.id),
                            ),
                            builder: (fees, _) =>
                                Totals(items: selected, fees: fees),
                          ),
                        const SizedBox(height: 8),
                        FilledButton(
                          onPressed: selected.isEmpty
                              ? null
                              : () => startCheckout(
                                  context,
                                  selected,
                                  fromCart: true,
                                ),
                          child: Text(
                            'Mua hàng (${selected.fold<int>(0, (sum, line) => sum + line.quantity)})',
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}

class _CartItem extends StatelessWidget {
  const _CartItem(this.cart, this.line);
  final CartState cart;
  final CartLine line;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 7, right: 6),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Checkbox(
          value: line.selected,
          semanticLabel: 'Chọn ${line.product.name}',
          onChanged: (selected) => cart.select([line], selected ?? false),
        ),
        ClipRRect(
          borderRadius: BorderRadius.circular(8),
          child: SizedBox(
            width: 57,
            height: 57,
            child: MarketImage(line.product.image),
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                line.product.name,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
              ),
              if (line.variant case final variant?) Text(variant.name),
              Price(line.product.withVariant(line.variant)),
              QuantityPicker(
                value: line.quantity,
                max: line.stock,
                onChanged: (quantity) => cart.quantity(
                  line.product.id,
                  quantity,
                  variantId: line.variant?.id,
                ),
              ),
            ],
          ),
        ),
        IconButton(
          tooltip: 'Xóa sản phẩm',
          icon: const Icon(Icons.delete_outline),
          onPressed: () =>
              cart.quantity(line.product.id, 0, variantId: line.variant?.id),
        ),
      ],
    ),
  );
}

class Totals extends StatelessWidget {
  const Totals({
    super.key,
    required this.items,
    required this.fees,
    this.preview,
  });
  final List<CartLine> items;
  final Map<int, num> fees;
  final Json? preview;

  static num merchandise(Iterable<CartLine> items, Json? preview) {
    final value = preview?['subtotal'];
    return switch (value) {
      num amount => amount,
      String amount => num.tryParse(amount) ?? subtotal(items),
      _ => subtotal(items),
    };
  }

  static num shipping(Iterable<CartLine> items, Map<int, num> fees) => items
      .map((line) => line.product.shopId)
      .toSet()
      .fold(0, (sum, shop) => sum + (fees[shop] ?? 0));

  @override
  Widget build(BuildContext context) {
    final sub = merchandise(items, preview);
    final fee = shipping(items, fees);
    final shop = number(preview ?? {}, 'shop_discount');
    final platform = number(preview ?? {}, 'platform_discount');
    return Column(
      children: [
        _row('Tiền hàng', sub),
        _row('Phí vận chuyển', fee),
        if (shop > 0) _row('Mã gian hàng', -shop),
        if (platform > 0) _row('Mã của sàn', -platform),
        const Divider(height: 12),
        _row('Tổng thanh toán', sub + fee - shop - platform, emphasis: true),
      ],
    );
  }

  Widget _row(String label, num value, {bool emphasis = false}) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 2),
    child: Row(
      children: [
        Expanded(child: Text(label)),
        const SizedBox(width: 8),
        Text(
          money(value),
          style: TextStyle(
            color: ink,
            fontSize: emphasis ? 19 : 14,
            fontWeight: emphasis ? FontWeight.w800 : FontWeight.w600,
          ),
        ),
      ],
    ),
  );
}

const paymentLabels = {
  'COD': 'Thanh toán khi nhận hàng (COD)',
  'WALLET_ESCROW': 'Ví của sàn',
  'VNPAY_ESCROW': 'VNPAY',
  'MOMO_ESCROW': 'MoMo',
};

class CheckoutScreen extends StatefulWidget {
  const CheckoutScreen(this.lines, {super.key, required this.fromCart});
  final List<CartLine> lines;
  final bool fromCart;

  @override
  State<CheckoutScreen> createState() => _CheckoutScreenState();
}

class _CheckoutScreenState extends State<CheckoutScreen> {
  final _form = GlobalKey<FormState>();
  final _store = DeviceStore();
  final _address = TextEditingController();
  final _phone = TextEditingController();
  MarketApi? _prefillApi;
  List<String> _recentAddresses = [];
  bool _addressEdited = false;
  bool _phoneEdited = false;
  String _method = 'COD';
  bool _busy = false;
  String? _error;
  Json? _voucherPreview;
  final _platformCode = TextEditingController();
  final _shopCodes = <int, TextEditingController>{};
  Json _appliedVouchers = {};
  List<Json> _availableVouchers = [];
  bool _voucherBusy = false;
  String? _voucherMessage;

  @override
  void initState() {
    super.initState();
    for (final line in widget.lines) {
      _shopCodes.putIfAbsent(line.product.shopId, TextEditingController.new);
    }
  }

  List<Json> get _orderLines =>
      widget.lines.map((line) => line.toOrder()).toList();

  Future<void> _vouchers({required bool list}) async {
    if (_busy || _voucherBusy) return;
    final api = MarketScope.of(context).api!;
    setState(() {
      _voucherBusy = true;
      _voucherMessage = null;
    });
    try {
      if (list) {
        final rows = await api.list(
          '/api/vouchers',
          query: {'items': jsonEncode(_orderLines)},
        );
        if (mounted) {
          setState(() {
            _availableVouchers = rows;
            if (rows.isEmpty) {
              _voucherMessage = 'Chưa có mã phù hợp với giỏ hàng.';
            }
          });
        }
      } else {
        final platform = _platformCode.text.trim();
        final shops = {
          for (final entry in _shopCodes.entries)
            if (entry.value.text.trim().isNotEmpty)
              '${entry.key}': entry.value.text.trim(),
        };
        final codes = {
          if (platform.isNotEmpty) 'platform_voucher': platform,
          if (shops.isNotEmpty) 'shop_vouchers': shops,
        };
        final row = await api.post('/api/vouchers/preview', {
          'items': _orderLines,
          ...codes,
        });
        if (mounted) {
          setState(() {
            _appliedVouchers = codes;
            _voucherPreview = row;
            _voucherMessage = number(row, 'discount') > 0
                ? 'Đã áp dụng mã giảm giá.'
                : 'Đã bỏ mã giảm giá.';
          });
        }
      }
    } catch (error) {
      if (mounted) setState(() => _voucherMessage = errorText(error));
    } finally {
      if (mounted) setState(() => _voucherBusy = false);
    }
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final scope = MarketScope.of(context);
    final api = scope.api;
    final buyer = scope.session;
    if (api == _prefillApi) return;
    _prefillApi = buyer?.role == 'Buyer' ? api : null;
    if (api == null || buyer == null || buyer.role != 'Buyer') return;
    _prefillPhone(api);
    _prefillAddress(api, buyer.userId);
  }

  bool _canPrefill(MarketApi api) => mounted && identical(_prefillApi, api);

  Future<void> _prefillPhone(MarketApi api) async {
    try {
      final profile = await api.get('/api/auth/me');
      if (_canPrefill(api) && !_busy && !_phoneEdited) {
        final phone = profile['phone'];
        if (phone is String) _phone.text = phone.trim();
      }
    } on ApiException {
      // The buyer can enter a phone number manually.
    }
  }

  Future<void> _prefillAddress(MarketApi api, int buyerId) async {
    var recent = <String>[];
    if (buyerId > 0) {
      try {
        recent = await _store.readRecentAddresses(api.server, buyerId);
      } catch (_) {
        // Try order history when local storage is unavailable.
      }
    }
    if (!_canPrefill(api)) return;
    if (recent.isNotEmpty) {
      setState(() => _recentAddresses = recent);
      if (!_busy && !_addressEdited) _address.text = recent.first;
      return;
    }
    try {
      // The buyer orders endpoint returns orders from newest to oldest.
      final orders = await api.list('/api/buyer/orders');
      if (_canPrefill(api) && !_busy && !_addressEdited && orders.isNotEmpty) {
        final address = orders.first['shipping_address'];
        if (address is String) _address.text = address.trim();
      }
    } on ApiException {
      // The buyer can enter an address manually.
    }
  }

  static String _normalizePhone(String phone) => phone.replaceAll(' ', '');
  // Same rule as the server: 10 digits, mobile prefixes 03/05/07/08/09.
  static final _vietnamesePhone = RegExp(r'^0[35789][0-9]{8}$');

  @override
  void dispose() {
    _address.dispose();
    _phone.dispose();
    _platformCode.dispose();
    for (final field in _shopCodes.values) {
      field.dispose();
    }
    super.dispose();
  }

  Future<void> _place(Map<int, num> fees) async {
    if (_busy || _voucherBusy) return;
    FocusScope.of(context).unfocus();
    final invalid = _form.currentState!.validateGranularly();
    if (invalid.isNotEmpty) {
      await Scrollable.ensureVisible(
        invalid.first.context,
        duration: const Duration(milliseconds: 200),
      );
      return;
    }
    final scope = MarketScope.of(context);
    final api = scope.api!;
    final buyerId = scope.session?.userId ?? 0;
    final address = _address.text.trim();
    final phone = _normalizePhone(_phone.text);
    if (widget.lines.any((line) => !fees.containsKey(line.product.shopId))) {
      setState(
        () => _error = 'Không báo được phí vận chuyển cho một gian hàng. Vui lòng kiểm tra giỏ hàng.',
      );
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    var checkoutSent = false;
    var checkoutSucceeded = false;
    try {
      if (_method == 'VNPAY_ESCROW' || _method == 'MOMO_ESCROW') {
        final preview = _appliedVouchers.isEmpty
            ? _voucherPreview
            : await api.post('/api/vouchers/preview', {
                'items': _orderLines,
                ..._appliedVouchers,
              });
        final total =
            Totals.merchandise(widget.lines, preview) +
            Totals.shipping(widget.lines, fees) -
            number(preview ?? {}, 'discount');
        if (!mounted) return;
        final payment = await api.get(
          '/api/escrow/mock-qr-payment',
          auth: false,
          query: {
            'amount': '$total',
            'payment_method': _method,
            'order_ref': 'ESCROW-${DateTime.now().millisecondsSinceEpoch}',
          },
        );
        if (!mounted) return;
        final expiresAt = DateTime.now().add(
          Duration(seconds: number(payment, 'expires_in_seconds').toInt()),
        );
        final confirmed = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: Text('Thanh toán ${paymentLabels[_method]}'),
            content: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    money(total),
                    style: const TextStyle(
                      fontSize: 22,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  Text(string(payment, 'order_ref')),
                  QrImage(string(payment, 'qr_image_base64')),
                  const Text(
                    'Mã QR mô phỏng. Bấm xác nhận để đặt đơn thử nghiệm.',
                  ),
                ],
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('Quay lại'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('Xác nhận thanh toán'),
              ),
            ],
          ),
        );
        if (confirmed != true || !mounted) return;
        if (DateTime.now().isAfter(expiresAt)) {
          throw const ApiException('Mã QR đã hết hạn. Vui lòng tạo mã mới.');
        }
      }
      checkoutSent = true;
      final result = await api.post('/api/orders/checkout', {
        'items': _orderLines,
        ..._appliedVouchers,
        'shipping_address': address,
        'phone': phone,
        'payment_method': _method,
        ...MarketApi.deliveryLocation,
      });
      checkoutSucceeded = true;
      if (buyerId > 0) {
        try {
          await _store.saveRecentAddress(api.server, buyerId, address);
        } catch (_) {
          // A local storage failure does not undo a successful order.
        }
      }
      if (widget.fromCart) scope.cart.purchased(widget.lines);
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute<void>(
          builder: (_) => CheckoutSuccess(objects(result['orders'])),
        ),
      );
    } catch (error) {
      if (mounted) {
        setState(
          () => _error =
              checkoutSent && error is ApiException && error.statusCode == null
              ? 'Chưa xác nhận được kết quả đặt hàng. Hãy kiểm tra Đơn mua trước khi thử lại. ${error.message}'
              : errorText(error),
        );
      }
    } finally {
      if (mounted && !checkoutSucceeded) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        appBar: AppBar(title: const Text('Thanh toán')),
        body: ResourcePage<Map<int, num>>(
          load: () => api.quote(widget.lines.map((line) => line.product.id)),
          builder: (fees, _) => Form(
            key: _form,
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(14),
              child: ListBody(
                children: [
                  const Text(
                    'Địa chỉ nhận hàng',
                    style: TextStyle(fontSize: 20, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 10),
                  TextFormField(
                    controller: _address,
                    minLines: 1,
                    maxLines: 3,
                    enabled: !_busy,
                    onChanged: (_) => _addressEdited = true,
                    decoration: const InputDecoration(
                      labelText: 'Số nhà, đường, phường/xã, tỉnh/thành',
                    ),
                    validator: (v) => (v ?? '').trim().characters.length < 10
                        ? 'Vui lòng nhập địa chỉ có ít nhất 10 ký tự.'
                        : null,
                  ),
                  if (_recentAddresses.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    const Text('Địa chỉ gần đây'),
                    Wrap(
                      spacing: 8,
                      children: [
                        for (final address in _recentAddresses)
                          ActionChip(
                            label: Text(
                              address,
                              overflow: TextOverflow.ellipsis,
                            ),
                            tooltip: address,
                            onPressed: _busy
                                ? null
                                : () {
                                    _addressEdited = true;
                                    _address.text = address;
                                  },
                          ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 8),
                  TextFormField(
                    controller: _phone,
                    enabled: !_busy,
                    onChanged: (_) => _phoneEdited = true,
                    keyboardType: TextInputType.phone,
                    autofillHints: const [AutofillHints.telephoneNumber],
                    decoration: const InputDecoration(
                      labelText: 'Số điện thoại',
                    ),
                    validator: (v) =>
                        _vietnamesePhone.hasMatch(_normalizePhone(v ?? ''))
                        ? null
                        : 'Nhập số điện thoại gồm 10 chữ số, bắt đầu bằng 0.',
                  ),
                  const SizedBox(height: 20),
                  const Text(
                    'Phương thức thanh toán',
                    style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 8),
                  DropdownButtonFormField<String>(
                    initialValue: _method,
                    isExpanded: true,
                    items: [
                      for (final method in paymentLabels.entries)
                        DropdownMenuItem(
                          value: method.key,
                          child: Text(method.value),
                        ),
                    ],
                    onChanged: _busy
                        ? null
                        : (value) => setState(() => _method = value!),
                  ),
                  const SizedBox(height: 14),
                  for (final line in widget.lines)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(line.product.name),
                      subtitle: Text(
                        '${line.product.shop} · ${line.variant == null ? '' : '${line.variant!.name} · '}×${line.quantity}',
                      ),
                      trailing: Text(money(line.total)),
                    ),
                  _voucherFields(),
                  const SizedBox(height: 12),
                  Totals(
                    items: widget.lines,
                    fees: fees,
                    preview: _voucherPreview,
                  ),
                  const SizedBox(height: 16),
                  if (_error != null)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Text(
                        _error!,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  FilledButton(
                    onPressed: _busy || _voucherBusy
                        ? null
                        : () => _place(fees),
                    child: Text(_busy ? 'Đang xử lý…' : 'Đặt hàng'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _voucherFields() {
    final shops = {
      for (final line in widget.lines) line.product.shopId: line.product.shop,
    };
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text(
        'Mã giảm giá',
        style: TextStyle(fontWeight: FontWeight.w800),
      ),
      subtitle: _appliedVouchers.isEmpty
          ? null
          : Text(
              'Đã áp dụng · −${money(number(_voucherPreview ?? {}, 'discount'))}',
            ),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      children: [
        _voucherField(_platformCode, 'Mã của sàn'),
        for (final entry in _shopCodes.entries)
          _voucherField(entry.value, 'Mã gian hàng · ${shops[entry.key]}'),
        Wrap(
          spacing: 8,
          children: [
            OutlinedButton(
              onPressed: _busy || _voucherBusy
                  ? null
                  : () => _vouchers(list: false),
              child: const Text('Áp dụng'),
            ),
            TextButton(
              onPressed: _busy || _voucherBusy
                  ? null
                  : () => _vouchers(list: true),
              child: const Text('Xem mã có thể dùng'),
            ),
          ],
        ),
        if (_voucherMessage != null) Text(_voucherMessage!),
        Wrap(
          spacing: 6,
          children: [
            for (final voucher in _availableVouchers)
              ActionChip(
                label: Text(
                  '${string(voucher, 'code')} · −${money(number(voucher, 'discount'))}',
                ),
                onPressed: _busy || _voucherBusy
                    ? null
                    : () {
                        final field = voucher['scope'] == 'PLATFORM'
                            ? _platformCode
                            : _shopCodes[number(voucher, 'shop_id').toInt()];
                        field?.text = string(voucher, 'code');
                      },
              ),
          ],
        ),
      ],
    );
  }

  Widget _voucherField(TextEditingController controller, String label) =>
      Padding(
        padding: const EdgeInsets.only(bottom: 8),
        child: TextField(
          controller: controller,
          enabled: !_busy && !_voucherBusy,
          maxLength: 40,
          textCapitalization: TextCapitalization.characters,
          decoration: InputDecoration(labelText: label, counterText: ''),
        ),
      );
}

class CheckoutSuccess extends StatelessWidget {
  const CheckoutSuccess(this.orders, {super.key});
  final List<Json> orders;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Đặt hàng thành công')),
    body: ListView(
      padding: const EdgeInsets.all(18),
      children: [
        const Icon(Icons.check_circle_outline, color: forest, size: 70),
        const SizedBox(height: 12),
        Text(
          'Đã đặt ${orders.length} đơn hàng',
          textAlign: TextAlign.center,
          style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 12),
        for (final order in orders)
          ListTile(
            title: Text(
              'Đơn #${number(order, 'order_id')} · ${string(order, 'shop_name')}',
            ),
            trailing: Text(money(number(order, 'final_amount'))),
          ),
        const SizedBox(height: 16),
        FilledButton(
          onPressed: () => Navigator.of(context).pushReplacement(
            MaterialPageRoute<void>(builder: (_) => const BuyerOrdersScreen()),
          ),
          child: const Text('Xem Đơn mua'),
        ),
        TextButton(
          onPressed: () =>
              Navigator.of(context).popUntil((route) => route.isFirst),
          child: const Text('Tiếp tục mua sắm'),
        ),
      ],
    ),
  );
}
