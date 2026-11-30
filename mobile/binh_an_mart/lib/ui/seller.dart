import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

import '../market_api.dart';
import '../market_models.dart';
import '../market_scope.dart';
import 'catalog.dart';
import 'market_widgets.dart';

class SellerScreen extends StatefulWidget {
  const SellerScreen({super.key});
  @override
  State<SellerScreen> createState() => _SellerScreenState();
}

class _SellerScreenState extends State<SellerScreen> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final scope = MarketScope.of(context);
    final api = scope.api!;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Kênh người bán'),
        actions: [
          PopupMenuButton<String>(
            tooltip: 'Tài khoản và cài đặt',
            onSelected: (value) =>
                value == 'settings' ? scope.settings() : scope.logout(),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'settings', child: Text('Cài đặt máy chủ')),
              PopupMenuItem(value: 'logout', child: Text('Đăng xuất')),
            ],
          ),
        ],
      ),
      body: switch (_tab) {
        0 => _Summary(api),
        1 => _SellerOrders(api),
        2 => _SellerProducts(api),
        _ => _Wallet(api),
      },
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (value) => setState(() => _tab = value),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.space_dashboard_outlined),
            label: 'Tổng quan',
          ),
          NavigationDestination(
            icon: Icon(Icons.receipt_long_outlined),
            label: 'Đơn hàng',
          ),
          NavigationDestination(
            icon: Icon(Icons.inventory_2_outlined),
            label: 'Sản phẩm',
          ),
          NavigationDestination(
            icon: Icon(Icons.account_balance_wallet_outlined),
            label: 'Ví',
          ),
        ],
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary(this.api);
  final MarketApi api;

  Future<(Json, List<Json>)> _load() => (
    api.get('/api/shop/profile'),
    api.list('/api/shop/products', query: {'low_stock_only': 'true'}),
  ).wait;

  @override
  Widget build(BuildContext context) => ResourcePage<(Json, List<Json>)>(
    load: _load,
    builder: (data, refresh) {
      final (shop, lowStock) = data;
      return RefreshIndicator(
        onRefresh: refresh,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(13),
          children: [
            Container(
              padding: const EdgeInsets.all(19),
              decoration: BoxDecoration(
                color: forest,
                borderRadius: BorderRadius.circular(18),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.storefront_outlined, color: Colors.white),
                  const SizedBox(height: 8),
                  Text(
                    string(shop, 'shop_name'),
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 23,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  Text(
                    string(shop, 'address'),
                    style: const TextStyle(color: mint),
                  ),
                  const SizedBox(height: 18),
                  const Text('Số dư ví', style: TextStyle(color: mint)),
                  Text(
                    money(number(shop, 'wallet_balance')),
                    style: const TextStyle(
                      color: Colors.white,
                      fontSize: 28,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  Text(
                    'Phí hoa hồng: ${(number(shop, 'commission_rate') * 100).toStringAsFixed(1)}%',
                    style: const TextStyle(color: mint),
                  ),
                ],
              ),
            ),
            const SectionTitle('Cảnh báo tồn kho', Icons.warning_amber),
            if (lowStock.isEmpty)
              const EmptyPanel('Không có sản phẩm sắp hết hàng.'),
            for (final product in lowStock)
              ListTile(
                title: Text(string(product, 'name')),
                trailing: Text('Còn ${number(product, 'stock_quantity')}'),
              ),
          ],
        ),
      );
    },
  );
}

class _SellerOrders extends StatefulWidget {
  const _SellerOrders(this.api);
  final MarketApi api;
  @override
  State<_SellerOrders> createState() => _SellerOrdersState();
}

class _SellerOrdersState extends State<_SellerOrders> {
  int? _packing;

  Future<void> _pack(int id, Future<void> Function() refresh) async {
    if (_packing != null) return;
    setState(() => _packing = id);
    try {
      await widget.api.post('/api/shop/orders/$id/pack');
      if (!mounted) return;
      message(context, 'Đã đóng gói và tạo tem QR.');
      await refresh();
      if (mounted) await openPage<void>(context, _Waybill(id));
    } catch (error) {
      if (mounted) message(context, errorText(error));
    } finally {
      if (mounted) setState(() => _packing = null);
    }
  }

  @override
  Widget build(BuildContext context) => ResourcePage<List<Purchase>>(
    load: () => widget.api.orders('/api/shop/orders'),
    builder: (orders, refresh) => RefreshIndicator(
      onRefresh: refresh,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(10),
        children: [
          if (orders.isEmpty) const EmptyPanel('Chưa có đơn hàng.'),
          for (final order in orders)
            Card(
              child: Padding(
                padding: const EdgeInsets.all(11),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      'Đơn #${order.id} · ${statusLabel(order.status)}',
                      style: const TextStyle(
                        color: forest,
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                    Text(dateLabel(string(order.json, 'created_at'))),
                    const Divider(),
                    for (final item in order.items)
                      Text(
                        '${string(item, 'product_name', 'Sản phẩm')} ×${number(item, 'quantity')}',
                      ),
                    const SizedBox(height: 5),
                    Text(
                      'Thành tiền: ${money(order.total)}',
                      style: const TextStyle(fontWeight: FontWeight.w800),
                    ),
                    const SizedBox(height: 8),
                    if (['PENDING', 'PAID_ESCROW'].contains(order.status))
                      FilledButton.icon(
                        onPressed: _packing == null
                            ? () => _pack(order.id, refresh)
                            : null,
                        icon: const Icon(Icons.qr_code),
                        label: Text(
                          _packing == order.id
                              ? 'Đang đóng gói…'
                              : 'Đóng gói & xuất QR',
                        ),
                      )
                    else if (order.json['package'] is Json)
                      OutlinedButton.icon(
                        onPressed: () =>
                            openPage<void>(context, _Waybill(order.id)),
                        icon: const Icon(Icons.receipt_long),
                        label: const Text('Xem vận đơn'),
                      ),
                  ],
                ),
              ),
            ),
        ],
      ),
    ),
  );
}

class _Waybill extends StatelessWidget {
  const _Waybill(this.id);
  final int id;

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return Scaffold(
      appBar: AppBar(title: Text('Vận đơn #$id')),
      body: ResourcePage<Json>(
        load: () => api.get('/api/discovery/waybill/$id'),
        builder: (bill, refresh) {
          final recipient = bill['recipient'] as Json? ?? {};
          final sender = bill['sender'] as Json? ?? {};
          final qr = bill['anti_tamper_qr'] as Json? ?? {};
          final token = string(qr, 'qr_token');
          return RefreshIndicator(
            onRefresh: refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.all(15),
              children: [
                Text(
                  string(bill, 'waybill_id'),
                  style: const TextStyle(
                    fontSize: 24,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.storefront_outlined),
                  title: Text(string(sender, 'shop_name')),
                  subtitle: Text(string(sender, 'address')),
                ),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.person_outline),
                  title: Text(string(recipient, 'name')),
                  subtitle: Text(
                    '${string(recipient, 'masked_phone')} · ${string(recipient, 'masked_address')}',
                  ),
                ),
                for (final item in objects(bill['items']))
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(string(item, 'product_name')),
                    trailing: Text('×${number(item, 'quantity')}'),
                  ),
                Text(
                  'Thu hộ COD: ${money(bill['is_cod'] == true ? number(bill, 'final_amount') : 0)}',
                  style: const TextStyle(fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 12),
                Center(child: QrImage(string(qr, 'qr_image_base64'))),
                if (token.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  OutlinedButton.icon(
                    onPressed: () async {
                      await Clipboard.setData(ClipboardData(text: token));
                      if (context.mounted) {
                        message(context, 'Đã sao chép mã tem.');
                      }
                    },
                    icon: const Icon(Icons.copy),
                    label: const Text('Sao chép mã token'),
                  ),
                  const SizedBox(height: 8),
                  ExpansionTile(
                    title: const Text('Mã tem'),
                    children: [
                      Padding(
                        padding: const EdgeInsets.all(8),
                        child: SelectableText(token),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          );
        },
      ),
    );
  }
}

class _SellerProducts extends StatelessWidget {
  const _SellerProducts(this.api);
  final MarketApi api;

  @override
  Widget build(BuildContext context) => ResourcePage<List<Json>>(
    load: () => api.list('/api/shop/products'),
    builder: (products, refresh) => RefreshIndicator(
      onRefresh: refresh,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(12),
        children: [
          FilledButton.icon(
            onPressed: () async {
              if (await openPage<bool>(context, const _AddProduct()) == true) {
                await refresh();
              }
            },
            icon: const Icon(Icons.add),
            label: const Text('Thêm sản phẩm'),
          ),
          const SizedBox(height: 8),
          if (products.isEmpty) const EmptyPanel('Chưa có sản phẩm.'),
          for (final product in products.map(Product.fromJson))
            Card(
              child: ListTile(
                leading: ClipRRect(
                  borderRadius: BorderRadius.circular(7),
                  child: SizedBox(
                    width: 54,
                    height: 54,
                    child: MarketImage(product.image),
                  ),
                ),
                title: Text(product.name),
                subtitle: Text(
                  '${money(product.price)} · Tồn kho: ${product.stock}',
                  style: TextStyle(color: product.stock <= 5 ? ochre : forest),
                ),
                trailing: product.stock <= 5
                    ? const Icon(Icons.warning_amber, color: ochre)
                    : null,
              ),
            ),
        ],
      ),
    ),
  );
}

class _AddProduct extends StatefulWidget {
  const _AddProduct();
  @override
  State<_AddProduct> createState() => _AddProductState();
}

class _AddProductState extends State<_AddProduct> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController();
  final _description = TextEditingController();
  final _price = TextEditingController();
  final _stock = TextEditingController();
  String _category = categories.first.$1;
  XFile? _photo;
  String? _uploaded;
  bool _busy = false;

  @override
  void dispose() {
    _name.dispose();
    _description.dispose();
    _price.dispose();
    _stock.dispose();
    super.dispose();
  }

  Future<void> _pick() async {
    try {
      final photo = await choosePhoto(context);
      if (mounted && photo != null) {
        setState(() {
          _photo = photo;
          _uploaded = null;
        });
      }
    } catch (error) {
      if (mounted) message(context, errorText(error));
    }
  }

  Future<void> _save() async {
    if (_busy || !_form.currentState!.validate()) return;
    final api = MarketScope.of(context).api!;
    setState(() => _busy = true);
    try {
      if (_photo case final photo?) {
        _uploaded ??= await api.upload('/api/shop/upload-image', photo.path);
      }
      await api.post('/api/shop/products', {
        'name': _name.text.trim(),
        'description': _description.text.trim(),
        'price': int.parse(_price.text.trim()),
        'stock_quantity': int.parse(_stock.text.trim()),
        'category': _category,
        if (_uploaded != null) 'images': jsonEncode([_uploaded]),
      });
      if (mounted) {
        message(context, 'Đã thêm sản phẩm.');
        Navigator.pop(context, true);
      }
    } catch (error) {
      if (mounted) message(context, errorText(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_busy,
    child: Scaffold(
      appBar: AppBar(title: const Text('Thêm sản phẩm')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(14),
          children: [
            TextFormField(
              controller: _name,
              enabled: !_busy,
              decoration: const InputDecoration(labelText: 'Tên sản phẩm'),
              validator: (value) => (value ?? '').trim().isEmpty
                  ? 'Vui lòng nhập tên sản phẩm.'
                  : null,
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _description,
              enabled: !_busy,
              minLines: 2,
              maxLines: 5,
              decoration: const InputDecoration(labelText: 'Mô tả'),
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _price,
              enabled: !_busy,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Giá bán (₫)'),
              validator: (value) =>
                  (int.tryParse((value ?? '').trim()) ?? 0) <= 0
                  ? 'Giá phải lớn hơn 0.'
                  : null,
            ),
            const SizedBox(height: 10),
            TextFormField(
              controller: _stock,
              enabled: !_busy,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Số lượng tồn kho'),
              validator: (value) =>
                  (int.tryParse((value ?? '').trim()) ?? -1) < 0
                  ? 'Vui lòng nhập số lượng từ 0 trở lên.'
                  : null,
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              initialValue: _category,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Danh mục'),
              items: [
                for (final (category, _, _, _) in categories)
                  DropdownMenuItem(
                    value: category,
                    child: Text(category, overflow: TextOverflow.ellipsis),
                  ),
              ],
              onChanged: _busy
                  ? null
                  : (value) => setState(() => _category = value!),
            ),
            const SizedBox(height: 10),
            OutlinedButton.icon(
              onPressed: _busy ? null : _pick,
              icon: const Icon(Icons.add_a_photo_outlined),
              label: Text(
                _photo == null ? 'Thêm ảnh sản phẩm' : 'Đổi ảnh sản phẩm',
              ),
            ),
            if (_photo case final photo?)
              Image.file(File(photo.path), height: 130, fit: BoxFit.contain),
            const SizedBox(height: 12),
            FilledButton(
              onPressed: _busy ? null : _save,
              child: Text(_busy ? 'Đang lưu…' : 'Lưu sản phẩm'),
            ),
          ],
        ),
      ),
    ),
  );
}

class _Wallet extends StatelessWidget {
  const _Wallet(this.api);
  final MarketApi api;

  @override
  Widget build(BuildContext context) => ResourcePage<List<Json>>(
    load: () => api.list('/api/escrow/shop-transactions'),
    builder: (transactions, refresh) => RefreshIndicator(
      onRefresh: refresh,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(10),
        children: [
          const SectionTitle(
            'Lịch sử giao dịch ví',
            Icons.account_balance_wallet_outlined,
          ),
          if (transactions.isEmpty) const EmptyPanel('Chưa có giao dịch.'),
          for (final tx in transactions)
            Card(
              child: ListTile(
                title: Text(switch (string(tx, 'transaction_type')) {
                  'PAYOUT_RELEASE' => 'Giải ngân',
                  'PAYOUT_CLAWBACK' => 'Thu hồi giải ngân',
                  _ => 'Biến động số dư',
                }),
                subtitle: Text(
                  '${dateLabel(string(tx, 'created_at'))}\nSố dư: ${money(number(tx, 'balance_after'))}'
                  '\n${string(tx, 'description')}',
                ),
                trailing: Text(money(number(tx, 'amount'))),
              ),
            ),
        ],
      ),
    ),
  );
}
