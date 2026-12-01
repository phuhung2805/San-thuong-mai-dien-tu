import 'dart:convert';

import 'package:cached_network_image/cached_network_image.dart';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:intl/intl.dart';

import '../api_client.dart';
import '../market_models.dart';
import '../market_scope.dart';

const ink = Color(0xFF12372D);
const forest = Color(0xFF006249);
const mint = Color(0xFFDAF0E3);
const paper = Color(0xFFF5F7F2);
const ochre = Color(0xFF9A4B15);
const amber = Color(0xFFF5C77D);

final _money = NumberFormat.decimalPattern('vi_VN');
String money(num amount) => '${_money.format(amount)}₫';
String dateLabel(String value) {
  if (value.isEmpty) return '';
  final parsed = DateTime.tryParse(
    value.endsWith('Z') || RegExp(r'[+-]\d\d:\d\d$').hasMatch(value)
        ? value
        : '${value}Z',
  );
  return parsed == null
      ? ''
      : DateFormat('HH:mm · dd/MM/yyyy').format(parsed.toLocal());
}

String errorText(Object? error) => error is ApiException
    ? error.message
    : 'Không thể hoàn tất thao tác. Vui lòng thử lại.';

void message(BuildContext context, String text) =>
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));

class EmptyPanel extends StatelessWidget {
  const EmptyPanel(
    this.label, {
    super.key,
    this.icon = Icons.inbox_outlined,
    this.retry,
  });
  final String label;
  final IconData icon;
  final VoidCallback? retry;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, color: forest, size: 34),
          const SizedBox(height: 10),
          Text(label, textAlign: TextAlign.center),
          if (retry != null)
            TextButton(onPressed: retry, child: const Text('Thử lại')),
        ],
      ),
    ),
  );
}

class MarketImage extends StatelessWidget {
  const MarketImage(this.path, {super.key, this.fit = BoxFit.cover});
  final String? path;
  final BoxFit fit;
  static const fallback = ColoredBox(
    color: Color(0xFFE7EEE8),
    child: Center(child: Icon(Icons.image_outlined, color: forest)),
  );

  @override
  Widget build(BuildContext context) {
    final url = MarketScope.of(context).api?.imageUrl(path);
    return url == null
        ? fallback
        : CachedNetworkImage(
            imageUrl: url.toString(),
            fit: fit,
            fadeInDuration: const Duration(milliseconds: 140),
            placeholder: (_, _) => fallback,
            errorWidget: (_, _, _) => fallback,
          );
  }
}

class QrImage extends StatelessWidget {
  const QrImage(this.data, {super.key});
  final String data;

  @override
  Widget build(BuildContext context) {
    if (data.isEmpty) return const EmptyPanel('Chưa có ảnh mã QR.');
    try {
      return Image.memory(
        base64Decode(data.split(',').last),
        width: 206,
        height: 206,
        fit: BoxFit.contain,
        semanticLabel: 'Mã QR',
        errorBuilder: (_, _, _) =>
            const EmptyPanel('Không đọc được ảnh mã QR.'),
      );
    } on FormatException {
      return const EmptyPanel('Không đọc được ảnh mã QR.');
    }
  }
}

Future<XFile?> choosePhoto(BuildContext context) async {
  final source = await showModalBottomSheet<ImageSource>(
    context: context,
    builder: (context) => SafeArea(
      child: Wrap(
        children: [
          ListTile(
            leading: const Icon(Icons.photo_camera_outlined),
            title: const Text('Chụp ảnh'),
            onTap: () => Navigator.pop(context, ImageSource.camera),
          ),
          ListTile(
            leading: const Icon(Icons.photo_library_outlined),
            title: const Text('Chọn từ thư viện'),
            onTap: () => Navigator.pop(context, ImageSource.gallery),
          ),
        ],
      ),
    ),
  );
  if (source == null) return null;
  return ImagePicker().pickImage(
    source: source,
    maxWidth: 1600,
    imageQuality: 85,
  );
}

class Price extends StatelessWidget {
  const Price(this.product, {super.key, this.large = false});
  final Product product;
  final bool large;

  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 6,
    runSpacing: 2,
    crossAxisAlignment: WrapCrossAlignment.center,
    children: [
      Text(
        money(product.price),
        style: TextStyle(
          fontWeight: FontWeight.w800,
          color: forest,
          fontSize: large ? 27 : 16,
        ),
      ),
      if (product.original > product.price)
        Text(
          money(product.original),
          style: const TextStyle(
            fontSize: 11,
            color: Color(0xFF52655B),
            decoration: TextDecoration.lineThrough,
          ),
        ),
    ],
  );
}

class TrustTag extends StatelessWidget {
  const TrustTag({super.key});

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 3),
    decoration: BoxDecoration(
      color: mint,
      borderRadius: BorderRadius.circular(5),
    ),
    child: const Text(
      'Giữ tiền đến khi nhận',
      maxLines: 1,
      overflow: TextOverflow.ellipsis,
      style: TextStyle(
        fontSize: 10,
        color: forest,
        fontWeight: FontWeight.w700,
      ),
    ),
  );
}

class ProductCard extends StatelessWidget {
  const ProductCard(this.product, {super.key, required this.onTap});
  final Product product;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Card(
    margin: EdgeInsets.zero,
    clipBehavior: Clip.antiAlias,
    child: InkWell(
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(
            child: Stack(
              fit: StackFit.expand,
              children: [
                MarketImage(product.image),
                if (product.discount > 0)
                  Positioned(
                    top: 8,
                    left: 8,
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        color: amber,
                        borderRadius: BorderRadius.circular(7),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 7,
                          vertical: 3,
                        ),
                        child: Text(
                          '-${product.discount}%',
                          style: const TextStyle(
                            color: Color(0xFF582D0C),
                            fontWeight: FontWeight.w800,
                            fontSize: 12,
                          ),
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(
                  height: 36,
                  child: Text(
                    product.name,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      height: 1.25,
                    ),
                  ),
                ),
                Price(product),
                const SizedBox(height: 4),
                Text(
                  '★ ${product.rating.toStringAsFixed(1)}  ·  Đã bán ${product.sold}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 11, color: ochre),
                ),
                Text(
                  string(product.json, 'shop_location', product.shop),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 11,
                    color: Color(0xFF52655B),
                  ),
                ),
                const SizedBox(height: 4),
                const TrustTag(),
              ],
            ),
          ),
        ],
      ),
    ),
  );
}

class QuantityPicker extends StatelessWidget {
  const QuantityPicker({
    super.key,
    required this.value,
    required this.max,
    required this.onChanged,
  });
  final int value, max;
  final ValueChanged<int> onChanged;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      IconButton(
        tooltip: 'Giảm số lượng',
        onPressed: value > 1 ? () => onChanged(value - 1) : null,
        icon: const Icon(Icons.remove_circle_outline),
      ),
      Text('$value', style: const TextStyle(fontWeight: FontWeight.w700)),
      IconButton(
        tooltip: 'Tăng số lượng',
        onPressed: value < max ? () => onChanged(value + 1) : null,
        icon: const Icon(Icons.add_circle_outline),
      ),
    ],
  );
}

class ResourcePage<T> extends StatefulWidget {
  const ResourcePage({super.key, required this.load, required this.builder});
  final Future<T> Function() load;
  final Widget Function(T, Future<void> Function()) builder;

  @override
  State<ResourcePage<T>> createState() => _ResourcePageState<T>();
}

class _ResourcePageState<T> extends State<ResourcePage<T>> {
  late Future<T> _data;

  @override
  void initState() {
    super.initState();
    _data = widget.load();
  }

  Future<void> _refresh() async {
    final data = widget.load();
    setState(() {
      _data = data;
    });
    await data.then<void>((_) {}, onError: (Object _) {});
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
    future: _data,
    builder: (_, snapshot) {
      if (snapshot.connectionState != ConnectionState.done) {
        return const Center(child: CircularProgressIndicator());
      }
      if (snapshot.hasError) {
        return EmptyPanel(
          errorText(snapshot.error),
          icon: Icons.cloud_off_outlined,
          retry: _refresh,
        );
      }
      return widget.builder(snapshot.requireData, _refresh);
    },
  );
}
