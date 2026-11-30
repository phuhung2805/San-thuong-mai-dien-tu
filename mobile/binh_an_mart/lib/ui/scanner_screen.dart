import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../api_client.dart';

import 'common.dart';

class ScannerScreen<T> extends StatefulWidget {
  const ScannerScreen({
    super.key,
    required this.onPickup,
    this.title = 'Quét lấy hàng',
    this.instruction = 'Đưa mã QR trên tem kiện hàng vào khung.',
  });

  final Future<T> Function(String token) onPickup;

  final String title;
  final String instruction;

  @override
  State<ScannerScreen<T>> createState() => _ScannerScreenState<T>();
}

class _ScannerScreenState<T> extends State<ScannerScreen<T>>
    with WidgetsBindingObserver {
  final _camera = MobileScannerController(
    formats: const [BarcodeFormat.qrCode],
    detectionSpeed: DetectionSpeed.normal,
  );
  bool _busy = false;
  bool _manual = false;
  bool _cameraAction = false;
  ApiException? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Android gửi sự kiện inactive khi hộp thoại xin quyền camera xuất hiện.
    if (!_camera.value.hasCameraPermission) return;
    if (state == AppLifecycleState.inactive) {
      unawaited(_camera.stop());
    } else if (state == AppLifecycleState.resumed) {
      unawaited(_camera.start());
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    unawaited(_camera.dispose());
    super.dispose();
  }

  void _detect(BarcodeCapture capture) {
    if (!mounted ||
        _busy ||
        _manual ||
        _error != null ||
        !ModalRoute.of(context)!.isCurrent) {
      return;
    }
    final token = capture.barcodes
        .map((barcode) => barcode.rawValue?.trim())
        .whereType<String>()
        .where((code) => code.isNotEmpty)
        .firstOrNull;
    if (token != null) unawaited(_submit(token));
  }

  Future<void> _submit(String token) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });

    try {
      final result = await widget.onPickup(token);
      if (mounted && ModalRoute.of(context)!.isCurrent) {
        unawaited(HapticFeedback.heavyImpact());
        unawaited(SystemSound.play(SystemSoundType.click));
        Navigator.of(context).pop(result);
      }
    } on ApiException catch (error) {
      if (mounted && ModalRoute.of(context)!.isCurrent) {
        setState(() {
          _busy = false;
          _error = error;
        });
      }
    }
  }

  Future<void> _enterManually() async {
    if (_manual || _busy) return;
    _manual = true;
    final token = await showDialog<String>(
      context: context,
      builder: (_) => const _ManualTokenDialog(),
    );
    if (!mounted) return;
    _manual = false;
    if (token != null) await _submit(token);
  }

  Future<void> _controlCamera(Future<void> Function() action) async {
    if (_cameraAction) return;
    setState(() => _cameraAction = true);
    try {
      await action();
    } on Exception {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Không điều khiển được camera.')),
        );
      }
    } finally {
      if (mounted) setState(() => _cameraAction = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        backgroundColor: const Color(0xFF111E1C),
        appBar: AppBar(
          foregroundColor: Colors.white,
          backgroundColor: const Color(0xFF111E1C),
          titleTextStyle: Theme.of(context).appBarTheme.titleTextStyle
              ?.copyWith(color: Colors.white),
          title: Text(widget.title),
          actions: [
            ValueListenableBuilder(
              valueListenable: _camera,
              builder: (context, state, _) => Row(
                children: [
                  IconButton(
                    tooltip: state.torchState == TorchState.on
                        ? 'Tắt đèn pin'
                        : 'Bật đèn pin',
                    onPressed:
                        !_busy &&
                            !_cameraAction &&
                            state.isRunning &&
                            state.torchState != TorchState.unavailable
                        ? () => _controlCamera(_camera.toggleTorch)
                        : null,
                    disabledColor: Colors.white38,
                    icon: Icon(
                      state.torchState == TorchState.on
                          ? Icons.flashlight_on
                          : Icons.flashlight_off,
                    ),
                  ),
                  IconButton(
                    tooltip: 'Đổi camera',
                    onPressed:
                        !_busy &&
                            !_cameraAction &&
                            state.isRunning &&
                            (state.availableCameras ?? 2) > 1
                        ? () => _controlCamera(() => _camera.switchCamera())
                        : null,
                    disabledColor: Colors.white38,
                    icon: const Icon(Icons.cameraswitch_outlined),
                  ),
                ],
              ),
            ),
          ],
        ),
        body: SafeArea(
          top: false,
          child: Stack(
            fit: StackFit.expand,
            children: [
              LayoutBuilder(
                builder: (context, constraints) {
                  final side = math.min(
                    constraints.maxWidth * .72,
                    constraints.maxHeight * .50,
                  );
                  final frame = Rect.fromCenter(
                    center: Offset(
                      constraints.maxWidth / 2,
                      constraints.maxHeight * .39,
                    ),
                    width: side,
                    height: side,
                  );
                  return MobileScanner(
                    controller: _camera,
                    onDetect: _detect,
                    scanWindow: frame,
                    errorBuilder: (context, error) => Align(
                      alignment: const Alignment(0, -.45),
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(
                          error.errorCode ==
                                  MobileScannerErrorCode.permissionDenied
                              ? 'Bạn có thể cấp quyền camera trong Cài đặt Android hoặc nhập mã thủ công.'
                              : 'Không mở được camera. Bạn có thể nhập mã thủ công.',
                          textAlign: TextAlign.center,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 16,
                          ),
                        ),
                      ),
                    ),
                    overlayBuilder: (context, _) => IgnorePointer(
                      child: Stack(
                        children: [
                          Positioned.fromRect(
                            rect: frame,
                            child: DecoratedBox(
                              decoration: BoxDecoration(
                                border: Border.all(
                                  color: const Color(0xFF82E9BE),
                                  width: 3,
                                ),
                                borderRadius: BorderRadius.circular(22),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                },
              ),
              Align(
                alignment: Alignment.bottomCenter,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 480),
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(16),
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        color: const Color(0xFF111E1C),
                        borderRadius: BorderRadius.circular(20),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            if (_error case final error?) ...[
                              MessagePanel(
                                error.message,
                                error: true,
                                warning: error.isTamper,
                              ),
                              TextButton(
                                onPressed: () => setState(() => _error = null),
                                style: TextButton.styleFrom(
                                  foregroundColor: const Color(0xFF82E9BE),
                                ),
                                child: const Text('Quét lại'),
                              ),
                            ] else ...[
                              Text(
                                _busy
                                    ? 'Đang xác thực tem…'
                                    : widget.instruction,
                                textAlign: TextAlign.center,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 16,
                                ),
                              ),
                              const SizedBox(height: 12),
                            ],
                            if (_busy)
                              const LinearProgressIndicator()
                            else
                              FilledButton.tonalIcon(
                                onPressed: _enterManually,
                                icon: const Icon(Icons.keyboard_outlined),
                                label: const Text('Nhập mã thủ công'),
                              ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ManualTokenDialog extends StatefulWidget {
  const _ManualTokenDialog();

  @override
  State<_ManualTokenDialog> createState() => _ManualTokenDialogState();
}

class _ManualTokenDialogState extends State<_ManualTokenDialog> {
  final _form = GlobalKey<FormState>();
  final _token = TextEditingController();

  @override
  void dispose() {
    _token.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Nhập mã thủ công'),
      scrollable: true,
      content: Form(
        key: _form,
        child: TextFormField(
          controller: _token,
          autofocus: true,
          autocorrect: false,
          enableSuggestions: false,
          minLines: 2,
          maxLines: 4,
          decoration: const InputDecoration(
            labelText: 'Mã trên tem',
            hintText: 'Dán mã đã sao chép từ vận đơn',
          ),
          validator: (value) => (value?.trim().isEmpty ?? true)
              ? 'Vui lòng nhập mã trên tem.'
              : null,
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Hủy'),
        ),
        FilledButton(
          onPressed: () {
            if (_form.currentState!.validate()) {
              Navigator.of(context).pop(_token.text.trim());
            }
          },
          child: const Text('Xác thực tem'),
        ),
      ],
    );
  }
}
