import 'dart:async';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api_client.dart';
import '../models.dart';
import 'common.dart';
import 'scanner_screen.dart';

class PackagesScreen extends StatefulWidget {
  const PackagesScreen({
    super.key,
    required this.api,
    required this.onSettings,
    required this.onLogout,
  });

  final DriverApi api;
  final VoidCallback onSettings;
  final VoidCallback onLogout;

  @override
  State<PackagesScreen> createState() => _PackagesScreenState();
}

class _PackagesScreenState extends State<PackagesScreen> {
  final _scroll = ScrollController();
  PackageFilter _filter = PackageFilter.all;
  List<DeliveryPackage> _packages = [];
  ApiException? _error;
  bool _loading = true;
  bool _actionPending = false;
  int _request = 0;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _load({PackageFilter? filter}) async {
    final request = ++_request;
    if (filter != null && filter != _filter && _scroll.hasClients) {
      _scroll.jumpTo(0);
    }
    setState(() {
      _loading = true;
      _error = null;
      if (filter != null && filter != _filter) {
        _filter = filter;
        _packages = [];
      }
    });
    try {
      final packages = await widget.api.packages(_filter);
      if (mounted && request == _request) setState(() => _packages = packages);
    } on ApiException catch (error) {
      if (mounted && request == _request) setState(() => _error = error);
    } finally {
      if (mounted && request == _request) setState(() => _loading = false);
    }
  }

  void _message(String text, {bool error = false}) {
    final messenger = ScaffoldMessenger.of(context);
    messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(text),
          backgroundColor: error ? Theme.of(context).colorScheme.error : null,
        ),
      );
  }

  Future<void> _runAction(Future<void> Function() action) async {
    if (_actionPending) return;
    setState(() => _actionPending = true);
    try {
      await action();
    } on ApiException catch (error) {
      if (mounted && error.statusCode != 401) {
        _message(error.message, error: true);
      }
    } finally {
      if (mounted) setState(() => _actionPending = false);
    }
  }

  Future<void> _scan() => _runAction(() async {
    final result = await Navigator.of(context).push<PickupResult>(
      MaterialPageRoute(
        builder: (_) =>
            ScannerScreen<PickupResult>(onPickup: widget.api.pickup),
      ),
    );
    if (!mounted || result == null) {
      return;
    }
    _message(
      'Đã lấy kiện #${result.packageId}. Kiện đã chuyển sang Đang giao.',
    );
    await _load(filter: PackageFilter.transit);
  });

  Future<void> _reportFailure(int id) async {
    if (_actionPending) return;
    final report = await showDialog<({String reason, String notes})>(
      context: context,
      builder: (_) => _FailureDialog(packageId: id),
    );
    if (!mounted || report == null) return;
    await _runAction(() async {
      await widget.api.reportFailure(id, report.reason, report.notes);
      if (!mounted) return;
      _message('Đã ghi nhận giao thất bại cho kiện #$id.');
      await _load(filter: PackageFilter.failed);
    });
  }

  Future<void> _reattempt(int id) => _runAction(() async {
    await widget.api.reattempt(id);
    if (!mounted) return;
    _message('Kiện #$id đã chuyển lại sang Đang giao.');
    await _load(filter: PackageFilter.transit);
  });

  Future<void> _directions(String address) async {
    final uri = Uri.https('www.google.com', '/maps/dir/', {
      'api': '1',
      'destination': address,
    });
    try {
      if (await launchUrl(uri, mode: LaunchMode.externalApplication)) return;
    } on Exception {
      // Thiết bị có thể không có ứng dụng mở đường dẫn.
    }
    if (mounted) _message('Không mở được Google Maps.', error: true);
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Giao hàng'),
        actions: [
          IconButton(
            onPressed: _actionPending ? null : widget.onSettings,
            tooltip: 'Cài đặt máy chủ',
            icon: const Icon(Icons.settings_outlined),
          ),
          IconButton(
            onPressed: _actionPending ? null : widget.onLogout,
            tooltip: 'Đăng xuất',
            icon: const Icon(Icons.logout),
          ),
          const SizedBox(width: 4),
        ],
      ),
      body: SafeArea(
        top: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 4),
              child: Text(
                'Kiện hàng',
                style: theme.textTheme.headlineMedium?.copyWith(
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
            if (widget.api.session case final session?)
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: Text(session.fullName, style: theme.textTheme.bodyLarge),
              ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Wrap(
                spacing: 8,
                children: [
                  for (final filter in PackageFilter.values)
                    ChoiceChip(
                      label: Text(filter.label),
                      selected: filter == _filter,
                      onSelected: _actionPending
                          ? null
                          : (_) => _load(filter: filter),
                    ),
                ],
              ),
            ),
            if (_actionPending || _loading)
              const LinearProgressIndicator(minHeight: 3)
            else
              const SizedBox(height: 3),
            Expanded(
              child: RefreshIndicator(
                onRefresh: _load,
                child: ListView.builder(
                  controller: _scroll,
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 16),
                  itemCount: 1 + _packages.length,
                  itemBuilder: (context, index) {
                    if (index == 0) return _listStatus();
                    final package = _packages[index - 1];
                    final direction = switch (package.status) {
                      PackageStatus.ready => package.shopAddress,
                      PackageStatus.transit => package.deliveryAddress,
                      _ => '',
                    };
                    return _PackageCard(
                      package: package,
                      onScan: _actionPending ? null : _scan,
                      onDirections: _actionPending || direction.trim().isEmpty
                          ? null
                          : () => _directions(direction),
                      onReport: _actionPending
                          ? null
                          : () => _reportFailure(package.id),
                      onReattempt: _actionPending
                          ? null
                          : () => _reattempt(package.id),
                    );
                  },
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _listStatus() {
    if (_error case final error?) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          MessagePanel(error.message, error: true),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: _loading ? null : _load,
            icon: const Icon(Icons.refresh),
            label: const Text('Tải lại danh sách'),
          ),
          const SizedBox(height: 12),
        ],
      );
    }
    if (_packages.isNotEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 32),
      child: Column(
        children: [
          Icon(
            Icons.inventory_2_outlined,
            size: 42,
            color: Theme.of(context).colorScheme.primary,
          ),
          const SizedBox(height: 12),
          Text(
            _loading
                ? 'Đang tải kiện hàng…'
                : 'Không có kiện hàng ở trạng thái này.',
            textAlign: TextAlign.center,
          ),
        ],
      ),
    );
  }
}

class _PackageCard extends StatelessWidget {
  const _PackageCard({
    required this.package,
    required this.onScan,
    required this.onDirections,
    required this.onReport,
    required this.onReattempt,
  });

  static final _currency = NumberFormat.currency(
    locale: 'vi_VN',
    symbol: 'đ',
    decimalDigits: 0,
  );
  final DeliveryPackage package;
  final VoidCallback? onScan;
  final VoidCallback? onDirections;
  final VoidCallback? onReport;
  final VoidCallback? onReattempt;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final status = package.status;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              alignment: WrapAlignment.spaceBetween,
              crossAxisAlignment: WrapCrossAlignment.center,
              spacing: 10,
              runSpacing: 8,
              children: [
                Text(
                  'Kiện #${package.id} · Đơn #${package.orderId}',
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w800,
                  ),
                ),
                _StatusBadge(status),
              ],
            ),
            const Divider(height: 24),
            _AddressLine(
              icon: Icons.storefront_outlined,
              label: 'Lấy tại',
              text: [
                package.shopName,
                package.shopAddress,
              ].where((value) => value.isNotEmpty).join('\n'),
            ),
            const SizedBox(height: 12),
            _AddressLine(
              icon: Icons.location_on_outlined,
              label: 'Giao đến',
              text: [
                package.deliveryAddress.isEmpty
                    ? 'Chưa có địa chỉ'
                    : package.deliveryAddress,
                if (package.maskedPhone.isNotEmpty)
                  'Điện thoại ${package.maskedPhone}',
              ].join('\n'),
            ),
            const SizedBox(height: 14),
            if (package.codAmount case final amount?)
              Text(
                'Thu hộ COD · ${_currency.format(amount)}',
                style: theme.textTheme.titleMedium?.copyWith(
                  color: const Color(0xFF85410D),
                  fontWeight: FontWeight.w800,
                ),
              )
            else
              const Text('Đã thanh toán qua sàn'),
            if (package.failureLabel case final reason?
                when reason.isNotEmpty) ...[
              const SizedBox(height: 10),
              Text(
                'Lý do thất bại · $reason',
                style: TextStyle(color: theme.colorScheme.error),
              ),
            ],
            if (status == PackageStatus.ready ||
                status == PackageStatus.transit) ...[
              const SizedBox(height: 14),
              if (status == PackageStatus.ready)
                FilledButton.icon(
                  onPressed: onScan,
                  icon: const Icon(Icons.qr_code_scanner),
                  label: const Text('Quét lấy hàng'),
                ),
              OutlinedButton.icon(
                onPressed: onDirections,
                icon: const Icon(Icons.near_me_outlined),
                label: const Text('Chỉ đường'),
              ),
              if (status == PackageStatus.transit) ...[
                OutlinedButton.icon(
                  style: OutlinedButton.styleFrom(
                    foregroundColor: theme.colorScheme.error,
                  ),
                  onPressed: onReport,
                  icon: const Icon(Icons.report_problem_outlined),
                  label: const Text('Báo giao thất bại'),
                ),
                const SizedBox(height: 8),
                const MessagePanel('Chờ khách quét tem nhận hàng'),
              ],
            ],
            if (status == PackageStatus.failed) ...[
              const SizedBox(height: 14),
              FilledButton.icon(
                onPressed: onReattempt,
                icon: const Icon(Icons.refresh),
                label: const Text('Giao lại'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _AddressLine extends StatelessWidget {
  const _AddressLine({
    required this.icon,
    required this.label,
    required this.text,
  });

  final IconData icon;
  final String label;
  final String text;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 21, color: theme.colorScheme.primary),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                label,
                style: theme.textTheme.labelLarge?.copyWith(
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 2),
              Text(text),
            ],
          ),
        ),
      ],
    );
  }
}

class _StatusBadge extends StatelessWidget {
  const _StatusBadge(this.status);
  final PackageStatus status;

  @override
  Widget build(BuildContext context) {
    final (background, foreground) = switch (status) {
      PackageStatus.ready => (const Color(0xFFFFEAC4), const Color(0xFF654107)),
      PackageStatus.transit => (
        const Color(0xFFDFECFF),
        const Color(0xFF174577),
      ),
      PackageStatus.delivered => (
        const Color(0xFFDBF3E5),
        const Color(0xFF15503A),
      ),
      PackageStatus.failed || PackageStatus.tampered => (
        const Color(0xFFFFE3E0),
        const Color(0xFF8E241D),
      ),
      _ => (const Color(0xFFE9ECEA), const Color(0xFF35423D)),
    };
    return DecoratedBox(
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(20),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 5, horizontal: 10),
        child: Text(
          status.label,
          style: TextStyle(
            color: foreground,
            fontWeight: FontWeight.w700,
            fontSize: 13,
          ),
        ),
      ),
    );
  }
}

class _FailureDialog extends StatefulWidget {
  const _FailureDialog({required this.packageId});
  final int packageId;

  @override
  State<_FailureDialog> createState() => _FailureDialogState();
}

class _FailureDialogState extends State<_FailureDialog> {
  final _notes = TextEditingController();
  String _reason = failureReasons.keys.first;

  @override
  void dispose() {
    _notes.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Báo giao thất bại'),
      scrollable: true,
      content: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisSize: MainAxisSize.min,
        children: [
          Text('Kiện #${widget.packageId}'),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            isExpanded: true,
            initialValue: _reason,
            decoration: const InputDecoration(labelText: 'Lý do'),
            selectedItemBuilder: (context) => [
              for (final label in failureReasons.values)
                Align(
                  alignment: Alignment.centerLeft,
                  child: Text(
                    label,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
            ],
            items: [
              for (final entry in failureReasons.entries)
                DropdownMenuItem(value: entry.key, child: Text(entry.value)),
            ],
            onChanged: (reason) => setState(() => _reason = reason!),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _notes,
            minLines: 2,
            maxLines: 4,
            decoration: const InputDecoration(
              labelText: 'Ghi chú (không bắt buộc)',
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Hủy'),
        ),
        FilledButton(
          onPressed: () =>
              Navigator.of(context)
                  .pop((reason: _reason, notes: _notes.text.trim())),
          child: const Text('Gửi báo cáo'),
        ),
      ],
    );
  }
}
