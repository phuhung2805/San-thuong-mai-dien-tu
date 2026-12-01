import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api_client.dart';
import '../market_api.dart';
import '../market_models.dart';
import '../market_scope.dart';
import 'catalog.dart';
import 'market_widgets.dart';
import 'scanner_screen.dart';

const _ordersPath = '/api/buyer/orders';

class BuyerOrdersScreen extends StatefulWidget {
  const BuyerOrdersScreen({super.key});
  @override
  State<BuyerOrdersScreen> createState() => _BuyerOrdersScreenState();
}

class _BuyerOrdersScreenState extends State<BuyerOrdersScreen> {
  String _tab = orderTabs.keys.first;
  bool _busy = false;

  Future<void> _action(
    Future<void> Function() run,
    Future<void> Function() refresh,
  ) async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      await run();
      if (mounted) await refresh();
    } catch (error) {
      if (mounted) message(context, errorText(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<bool> _confirm(
    String title,
    String description,
    String action,
  ) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          content: Text(description),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Quay lại'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(context, true),
              child: Text(action),
            ),
          ],
        ),
      ) ??
      false;

  Future<void> _receive(MarketApi api, Purchase order) async {
    final receipt = await openPage<(String, Json)>(
      context,
      ScannerScreen<(String, Json)>(
        title: 'Quét tem nhận hàng',
        onPickup: (token) async {
          final check = await api.post('/api/buyer/check-package', {
            'qr_token': token,
          });
          if (check['genuine'] != true ||
              number(check, 'order_id') != order.id) {
            throw const ApiException(
              'Tem này không khớp với đơn hàng đang mở.',
            );
          }
          return (token, check);
        },
      ),
    );
    if (receipt == null || !mounted) return;
    final (token, check) = receipt;
    final accepted = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: FractionallySizedBox(
          heightFactor: .75,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(18, 0, 18, 18),
            children: [
              Text(
                'Tem hợp lệ · Đơn #${order.id}',
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.w800,
                ),
              ),
              Text(string(check, 'shop_name')),
              const Divider(),
              for (final item in objects(check['items']))
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(orderItemName(item)),
                  trailing: Text('×${number(item, 'quantity')}'),
                ),
              const Divider(),
              Text(
                'Tiền cần trả khi nhận: ${money(number(check, 'cod_amount'))}',
                style: const TextStyle(fontWeight: FontWeight.w800),
              ),
              const SizedBox(height: 8),
              const Text(
                'Sau khi nhận kiện, hãy mở hộp kiểm tra hàng. Sàn tiếp tục giữ tiền trong thời gian kiểm tra.',
              ),
              const SizedBox(height: 14),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('Xác nhận nhận kiện'),
              ),
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('Quay lại'),
              ),
            ],
          ),
        ),
      ),
    );
    if (accepted != true || !mounted) return;
    final result = await api.post('/api/buyer/verify-package', {
      'qr_token': token,
    });
    if (mounted) {
      message(context, string(result, 'message', 'Đã xác nhận nhận kiện.'));
    }
  }

  @override
  Widget build(BuildContext context) {
    final scope = MarketScope.of(context);
    final api = scope.api!;
    final orderKey = buyerActivityKey(scope);
    return Scaffold(
      appBar: AppBar(title: const Text('Đơn mua')),
      body: ResourcePage<List<Purchase>>(
        load: () => observeOrders(api, orderKey),
        builder: (orders, refresh) {
          final statuses = orderTabs[_tab]!;
          final shown = statuses.isEmpty
              ? orders
              : orders
                    .where((order) => statuses.contains(order.status))
                    .toList();
          return Column(
            children: [
              SizedBox(
                height: 58,
                child: ListView(
                  scrollDirection: Axis.horizontal,
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  children: [
                    for (final tab in orderTabs.entries)
                      Padding(
                        padding: const EdgeInsets.only(right: 7),
                        child: ChoiceChip(
                          selected: tab.key == _tab,
                          onSelected: (_) => setState(() => _tab = tab.key),
                          label: Text(tab.key),
                        ),
                      ),
                  ],
                ),
              ),
              if (_busy) const LinearProgressIndicator(),
              Expanded(
                child: RefreshIndicator(
                  onRefresh: refresh,
                  child: ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(10, 4, 10, 18),
                    children: [
                      if (shown.isEmpty)
                        const EmptyPanel(
                          'Chưa có đơn hàng.',
                          icon: Icons.receipt_long_outlined,
                        ),
                      for (final order in shown)
                        _orderCard(order, api, refresh),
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

  Widget _orderCard(
    Purchase order,
    MarketApi api,
    Future<void> Function() refresh,
  ) {
    final status = order.status;
    final json = order.json;
    final package = json['package'] as Json? ?? {};
    final failed = string(package, 'failed_reason');
    final release = dateLabel(string(json, 'release_at'));
    final shopId = number(json, 'shop_id').toInt();
    void run(Future<void> Function() action) => _action(action, refresh);

    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(11, 7, 11, 11),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.storefront_outlined, color: forest),
              title: Text(string(json, 'shop_name', 'Đơn hàng'), maxLines: 2),
              subtitle: Text(
                'Đơn #${order.id} · ${statusLabel(status)}',
                style: const TextStyle(color: forest),
              ),
              onTap: shopId == 0 ? null : () => showShop(context, shopId),
            ),
            _OrderProgress(status),
            const Divider(),
            for (final item in order.items)
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: SizedBox(
                  width: 50,
                  height: 50,
                  child: MarketImage(string(item, 'image')),
                ),
                title: Text(
                  orderItemName(item),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                subtitle: Text('×${number(item, 'quantity')}'),
                trailing: Text(money(number(item, 'unit_price'))),
                onTap: () =>
                    showProduct(context, number(item, 'product_id').toInt()),
              ),
            if (failed.isNotEmpty) _OrderNote('Giao không thành công: $failed'),
            if (status == 'IN_TRANSIT')
              const _OrderNote(
                'Quét tem khi tài xế đến, trước khi nhận kiện hoặc trả tiền COD.',
              ),
            if (status == 'DELIVERED_VERIFIED')
              _OrderNote(
                'Hãy mở hộp và quay video kiểm tra hàng. Sàn giữ tiền${release.isEmpty ? '' : ' đến $release'}. '
                'Nếu có vấn đề, hãy khiếu nại trong thời hạn kiểm tra.',
              ),
            const Divider(),
            Text(
              'Giao đến: ${string(json, 'shipping_address')} · ${string(json, 'masked_phone')}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 5),
            Text(
              'Thành tiền  ${money(order.total)}',
              textAlign: TextAlign.right,
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.w800,
                color: forest,
              ),
            ),
            const SizedBox(height: 8),
            Wrap(
              alignment: WrapAlignment.end,
              spacing: 6,
              runSpacing: 6,
              children: [
                OutlinedButton(
                  onPressed: _busy
                      ? null
                      : () => openPage<void>(context, _HistoryPage(order.id)),
                  child: const Text('Lịch sử đơn'),
                ),
                if (['PENDING', 'PAID_ESCROW', 'PACKED'].contains(status))
                  OutlinedButton(
                    onPressed: _busy
                        ? null
                        : () => run(() async {
                            if (!await _confirm(
                              'Hủy đơn #${order.id}?',
                              'Đơn hàng sẽ dừng xử lý.',
                              'Hủy đơn',
                            )) {
                              return;
                            }
                            await api.post('/api/orders/${order.id}/cancel', {
                              'reason': 'Khách hàng yêu cầu hủy đơn',
                            });
                          }),
                    child: const Text('Hủy đơn'),
                  ),
                if ([
                  'IN_TRANSIT',
                  'DELIVERY_FAILED',
                  'DELIVERED_VERIFIED',
                ].contains(status))
                  OutlinedButton(
                    onPressed: _busy
                        ? null
                        : () => run(() async {
                            await openPage<bool>(context, _DisputePage(order));
                          }),
                    child: const Text('Khiếu nại'),
                  ),
                if (status == 'COMPLETED' && order.items.isNotEmpty)
                  OutlinedButton(
                    onPressed: _busy
                        ? null
                        : () => run(() async {
                            await openPage<bool>(context, _ReviewPage(order));
                          }),
                    child: const Text('Đánh giá'),
                  ),
                if (status == 'DELIVERED_VERIFIED')
                  FilledButton(
                    onPressed: _busy
                        ? null
                        : () => run(() async {
                            if (!await _confirm(
                              'Đã nhận đúng hàng?',
                              'Xác nhận sẽ hoàn tất đơn và chuyển tiền cho gian hàng.',
                              'Xác nhận',
                            )) {
                              return;
                            }
                            final result = await api.post(
                              '/api/buyer/orders/${order.id}/confirm-receipt',
                            );
                            if (mounted) {
                              message(context, string(result, 'message'));
                            }
                          }),
                    child: const Text('Đã nhận đúng hàng'),
                  ),
                if (status == 'IN_TRANSIT')
                  FilledButton.icon(
                    onPressed: _busy
                        ? null
                        : () => run(() => _receive(api, order)),
                    icon: const Icon(Icons.qr_code_scanner),
                    label: const Text('Quét tem nhận hàng'),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _OrderNote extends StatelessWidget {
  const _OrderNote(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.symmetric(vertical: 5),
    padding: const EdgeInsets.all(9),
    decoration: BoxDecoration(
      color: mint,
      borderRadius: BorderRadius.circular(9),
    ),
    child: Text(text, style: const TextStyle(color: ink, fontSize: 12)),
  );
}

class _OrderProgress extends StatelessWidget {
  const _OrderProgress(this.status);
  final String status;

  static const _steps = [
    'Đặt đơn',
    'Giữ tiền',
    'Đóng gói',
    'Đang giao',
    'Nhận kiện',
    'Hoàn tất',
  ];
  static const _reached = {
    'PENDING': 1,
    'PAID_ESCROW': 2,
    'PACKED': 3,
    'IN_TRANSIT': 4,
    'DELIVERY_FAILED': 4,
    'DISPUTED': 4,
    'DELIVERED_VERIFIED': 5,
    'COMPLETED': 6,
  };

  @override
  Widget build(BuildContext context) {
    final reached = _reached[status];
    if (reached == null) return const SizedBox.shrink();
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (var i = 0; i < _steps.length; i++)
          Expanded(
            child: Column(
              children: [
                Icon(
                  i < reached
                      ? Icons.check_circle
                      : Icons.radio_button_unchecked,
                  size: 18,
                  color: i < reached ? forest : Colors.grey,
                ),
                const SizedBox(height: 4),
                Text(
                  _steps[i],
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 9),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _HistoryPage extends StatelessWidget {
  const _HistoryPage(this.id);
  final int id;

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return Scaffold(
      appBar: AppBar(title: Text('Lịch sử đơn #$id')),
      body: ResourcePage<List<Json>>(
        load: () => api.list('/api/orders/$id/history'),
        builder: (history, refresh) => RefreshIndicator(
          onRefresh: refresh,
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            children: [
              if (history.isEmpty) const EmptyPanel('Chưa có lịch sử đơn.'),
              for (final entry in history)
                ListTile(
                  leading: const Icon(Icons.timeline, color: forest),
                  title: Text(statusLabel(string(entry, 'new_status'))),
                  subtitle: Text(
                    '${dateLabel(string(entry, 'created_at'))}\n${string(entry, 'notes')}',
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ReviewPage extends StatefulWidget {
  const _ReviewPage(this.order);
  final Purchase order;
  @override
  State<_ReviewPage> createState() => _ReviewPageState();
}

class _ReviewPageState extends State<_ReviewPage> {
  final _comment = TextEditingController();
  late int _product = number(widget.order.items.first, 'product_id').toInt();
  int _stars = 5;
  bool _busy = false;
  final _photos = <XFile>[];
  final _uploaded = <String, String>{};

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      final api = MarketScope.of(context).api!;
      final photos = <String>[];
      for (final photo in _photos) {
        photos.add(
          _uploaded[photo.path] ??= await api.upload(
            '/api/reviews/upload-image',
            photo.path,
          ),
        );
      }
      final review = await api.post('/api/reviews', {
        'order_id': widget.order.id,
        'product_id': _product,
        'rating': _stars,
        'comment': _comment.text.trim(),
        if (photos.isNotEmpty) 'photo_urls': photos,
      });
      if (mounted) {
        message(
          context,
          review['moderation_status'] == 'PENDING'
              ? 'Đánh giá đang chờ duyệt.'
              : 'Đã gửi đánh giá.',
        );
        Navigator.pop(context, true);
      }
    } catch (error) {
      if (mounted) message(context, errorText(error));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pickPhoto() async {
    try {
      final photo = await choosePhoto(context);
      if (mounted && photo != null && !_busy && _photos.length < 3) {
        setState(() => _photos.add(photo));
      }
    } catch (error) {
      if (mounted) message(context, errorText(error));
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_busy,
    child: Scaffold(
      appBar: AppBar(title: const Text('Đánh giá sản phẩm')),
      body: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          DropdownButtonFormField<int>(
            initialValue: _product,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Sản phẩm'),
            items: [
              for (final item in {
                for (final row in widget.order.items) row['product_id']: row,
              }.values)
                DropdownMenuItem(
                  value: number(item, 'product_id').toInt(),
                  child: Text(
                    string(item, 'product_name'),
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
            ],
            onChanged: _busy
                ? null
                : (value) => setState(() => _product = value!),
          ),
          const SizedBox(height: 10),
          Wrap(
            children: [
              for (var i = 1; i <= 5; i++)
                IconButton(
                  tooltip: '$i sao',
                  color: ochre,
                  onPressed: _busy ? null : () => setState(() => _stars = i),
                  icon: Icon(i <= _stars ? Icons.star : Icons.star_border),
                ),
            ],
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _comment,
            enabled: !_busy,
            minLines: 3,
            maxLines: 6,
            maxLength: 3000,
            decoration: const InputDecoration(labelText: 'Nhận xét'),
          ),
          Wrap(
            spacing: 6,
            children: [
              for (final (index, photo) in _photos.indexed)
                InputChip(
                  label: Text('Ảnh ${index + 1}'),
                  onDeleted: _busy
                      ? null
                      : () => setState(() => _photos.remove(photo)),
                ),
            ],
          ),
          OutlinedButton.icon(
            onPressed: _busy || _photos.length == 3 ? null : _pickPhoto,
            icon: const Icon(Icons.add_a_photo_outlined),
            label: Text('Thêm ảnh (${_photos.length}/3)'),
          ),
          const SizedBox(height: 14),
          FilledButton(
            onPressed: _busy ? null : _send,
            child: Text(_busy ? 'Đang gửi…' : 'Gửi đánh giá'),
          ),
        ],
      ),
    ),
  );
}

class _DisputePage extends StatefulWidget {
  const _DisputePage(this.order);
  final Purchase order;
  @override
  State<_DisputePage> createState() => _DisputePageState();
}

class _DisputePageState extends State<_DisputePage> {
  static const _reasons = [
    'Tem niêm phong QR bị rách/làm giả',
    'Nghi vấn tráo ruột kiện hàng',
    'Hàng hóa bên trong bị vỡ hỏng nặng',
    'Sai hàng hoàn toàn so với mô tả',
  ];
  final _notes = TextEditingController();
  String _reason = _reasons.first;
  XFile? _photo;
  String? _uploaded;
  bool _busy = false;

  @override
  void dispose() {
    _notes.dispose();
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

  Future<void> _send() async {
    if (_busy) return;
    final api = MarketScope.of(context).api!;
    setState(() => _busy = true);
    try {
      if (_photo case final photo?) {
        _uploaded ??= await api.upload(
          '/api/disputes/upload-evidence',
          photo.path,
        );
      }
      await api.post('/api/disputes', {
        'order_id': widget.order.id,
        'reason': _reason,
        'notes': _notes.text.trim(),
        'proof_image': _uploaded,
      });
      if (mounted) {
        message(context, 'Đã ghi nhận khiếu nại. Sàn tạm giữ tiền để xử lý.');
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
      appBar: AppBar(title: Text('Khiếu nại đơn #${widget.order.id}')),
      body: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          DropdownButtonFormField<String>(
            initialValue: _reason,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Lý do'),
            items: [
              for (final reason in _reasons)
                DropdownMenuItem(
                  value: reason,
                  child: Text(reason, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: _busy
                ? null
                : (value) => setState(() => _reason = value!),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _notes,
            enabled: !_busy,
            minLines: 3,
            maxLines: 6,
            decoration: const InputDecoration(labelText: 'Ghi chú'),
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: _busy ? null : _pick,
            icon: const Icon(Icons.add_a_photo_outlined),
            label: Text(
              _photo == null ? 'Thêm ảnh bằng chứng' : 'Đổi ảnh bằng chứng',
            ),
          ),
          if (_photo case final photo?)
            Text(photo.name, textAlign: TextAlign.center),
          const SizedBox(height: 10),
          FilledButton(
            onPressed: _busy ? null : _send,
            child: Text(_busy ? 'Đang gửi…' : 'Gửi khiếu nại'),
          ),
        ],
      ),
    ),
  );
}

String buyerActivityKey(MarketScope scope) =>
    'đơn:${scope.api!.server}:${scope.session!.userId}';

Future<List<Purchase>> observeOrders(MarketApi api, String key) async {
  final orders = await api.orders(_ordersPath);
  final prefs = SharedPreferencesAsync();
  final updates = await prefs.getStringList('$key:tin') ?? [];
  final previous = await prefs.getStringList(key);
  final statuses = <String, String>{};
  for (final entry in previous ?? <String>[]) {
    final parts = entry.split(':');
    if (parts.length == 2) statuses[parts.first] = parts.last;
  }
  for (final order in orders) {
    if (previous != null && statuses['${order.id}'] != order.status) {
      updates.insert(0, 'Đơn #${order.id} · ${statusLabel(order.status)}');
    }
  }
  await prefs.setStringList('$key:tin', updates.take(40).toList());
  await prefs.setStringList(key, [
    for (final order in orders) '${order.id}:${order.status}',
  ]);
  return orders;
}

class NotificationsPanel extends StatelessWidget {
  const NotificationsPanel({super.key});

  @override
  Widget build(BuildContext context) {
    final scope = MarketScope.of(context);
    if (scope.session?.role != 'Buyer') {
      return Center(
        child: FilledButton(
          onPressed: scope.login,
          child: const Text('Đăng nhập để xem thông báo'),
        ),
      );
    }
    final key = buyerActivityKey(scope);
    return ResourcePage<List<String>>(
      key: ValueKey(key),
      load: () async {
        await observeOrders(scope.api!, key);
        return await SharedPreferencesAsync().getStringList('$key:tin') ?? [];
      },
      builder: (updates, refresh) => RefreshIndicator(
        onRefresh: refresh,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            if (updates.isEmpty)
              const EmptyPanel(
                'Chưa có thông báo mới.',
                icon: Icons.notifications_none,
              ),
            for (final update in updates)
              ListTile(
                leading: const Icon(
                  Icons.notifications_outlined,
                  color: forest,
                ),
                title: Text(update),
                onTap: () => openPage<void>(context, const BuyerOrdersScreen()),
              ),
          ],
        ),
      ),
    );
  }
}
