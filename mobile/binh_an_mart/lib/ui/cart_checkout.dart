import 'package:flutter/material.dart';

import '../api_client.dart';
import '../cart_state.dart';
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

class CartScreen extends StatelessWidget {
  const CartScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final cart = MarketScope.of(context).cart;
    return Scaffold(
      appBar: AppBar(title: const Text('Giỏ hàng')),
      body: ListenableBuilder(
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
              Price(line.product),
              QuantityPicker(
                value: line.quantity,
                max: line.product.stock,
                onChanged: (quantity) =>
                    cart.quantity(line.product.id, quantity),
              ),
            ],
          ),
        ),
        IconButton(
          tooltip: 'Xóa sản phẩm',
          icon: const Icon(Icons.delete_outline),
          onPressed: () => cart.quantity(line.product.id, 0),
        ),
      ],
    ),
  );
}

class Totals extends StatelessWidget {
  const Totals({super.key, required this.items, required this.fees});
  final List<CartLine> items;
  final Map<int, num> fees;

  static num shipping(Iterable<CartLine> items, Map<int, num> fees) => items
      .map((line) => line.product.shopId)
      .toSet()
      .fold(0, (sum, shop) => sum + (fees[shop] ?? 0));

  @override
  Widget build(BuildContext context) {
    final sub = subtotal(items);
    final fee = shipping(items, fees);
    return Column(
      children: [
        _row('Tiền hàng', sub),
        _row('Phí vận chuyển', fee),
        const Divider(height: 12),
        _row('Tổng thanh toán', sub + fee, emphasis: true),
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
  final _address = TextEditingController();
  final _phone = TextEditingController();
  String _method = 'COD';
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _address.dispose();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _place(Map<int, num> fees) async {
    if (_busy || !_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    final scope = MarketScope.of(context);
    final api = scope.api!;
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
    try {
      if (_method == 'VNPAY_ESCROW' || _method == 'MOMO_ESCROW') {
        final total =
            subtotal(widget.lines) + Totals.shipping(widget.lines, fees);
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
        'items': widget.lines.map((line) => line.toOrder()).toList(),
        'shipping_address': _address.text.trim(),
        'phone': _phone.text.trim(),
        'payment_method': _method,
        ...MarketApi.deliveryLocation,
      });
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
      if (mounted) setState(() => _busy = false);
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
            child: ListView(
              padding: const EdgeInsets.all(14),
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
                  decoration: const InputDecoration(
                    labelText: 'Số nhà, đường, phường/xã, tỉnh/thành',
                  ),
                  validator: (v) => (v ?? '').trim().length < 5
                      ? 'Vui lòng nhập địa chỉ nhận hàng.'
                      : null,
                ),
                const SizedBox(height: 8),
                TextFormField(
                  controller: _phone,
                  enabled: !_busy,
                  keyboardType: TextInputType.phone,
                  autofillHints: const [AutofillHints.telephoneNumber],
                  decoration: const InputDecoration(labelText: 'Số điện thoại'),
                  validator: (v) =>
                      RegExp(r'^[+0-9][0-9 .-]{7,16}$')
                          .hasMatch((v ?? '').trim())
                      ? null
                      : 'Vui lòng nhập số điện thoại hợp lệ.',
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
                    subtitle: Text('${line.product.shop} · ×${line.quantity}'),
                    trailing: Text(money(line.total)),
                  ),
                Totals(items: widget.lines, fees: fees),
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
                  onPressed: _busy ? null : () => _place(fees),
                  child: Text(_busy ? 'Đang xử lý…' : 'Đặt hàng'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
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
