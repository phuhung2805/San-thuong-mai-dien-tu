import 'dart:async';

import 'package:flutter/material.dart';

import '../cart_state.dart';
import '../market_models.dart';
import '../market_scope.dart';
import 'cart_checkout.dart';
import 'market_widgets.dart';

const categories = <(String, String, IconData, Color)>[
  ('Điện tử & Công nghệ', 'Điện tử', Icons.headphones, Color(0xFFD8EEE6)),
  (
    'Thời trang nam & nữ',
    'Thời trang',
    Icons.checkroom_outlined,
    Color(0xFFFFE7DD),
  ),
  ('Nhà cửa & Đời sống', 'Nhà cửa', Icons.chair_outlined, Color(0xFFF2E8D4)),
  (
    'Mỹ phẩm & Chăm sóc cá nhân',
    'Làm đẹp',
    Icons.spa_outlined,
    Color(0xFFF3E5F2),
  ),
  (
    'Sách & Văn phòng phẩm',
    'Sách & bút',
    Icons.menu_book_outlined,
    Color(0xFFE3E9FA),
  ),
  (
    'Bách hóa & Thực phẩm',
    'Bách hóa',
    Icons.shopping_basket_outlined,
    Color(0xFFE8EFD5),
  ),
  ('Thể thao & Dã ngoại', 'Thể thao', Icons.sports_tennis, Color(0xFFDCEEF2)),
  ('Đồng hồ & Phụ kiện', 'Phụ kiện', Icons.watch_outlined, Color(0xFFF7E9D9)),
];

class CartAction extends StatelessWidget {
  const CartAction({super.key});

  @override
  Widget build(BuildContext context) {
    final cart = MarketScope.of(context).cart;
    return ListenableBuilder(
      listenable: cart,
      builder: (_, _) => IconButton(
        tooltip: 'Giỏ hàng',
        onPressed: () => openPage<void>(context, const CartScreen()),
        icon: Badge(
          isLabelVisible: cart.count > 0,
          label: Text(cart.count > 99 ? '99+' : '${cart.count}'),
          backgroundColor: amber,
          textColor: ink,
          child: const Icon(Icons.shopping_cart_outlined),
        ),
      ),
    );
  }
}

void showProduct(BuildContext context, int id) =>
    openPage<void>(context, ProductPage(id));
void showShop(BuildContext context, int id) =>
    openPage<void>(context, CatalogPage(shopId: id));

class HomeFeed extends StatelessWidget {
  const HomeFeed({super.key});

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return ProductFeed(
      load: (page) => api.products(const {}, page, 20),
      leading: [
        const MarketBanners(),
        const SizedBox(height: 12),
        const CategoryTiles(),
        ProductRail(
          title: 'Giảm giá hôm nay',
          icon: Icons.bolt,
          load: () => api.products(
            const {'on_sale': 'true', 'sort_by': 'discount_desc'},
            1,
            10,
          ),
          onSeeAll: () =>
              openPage<void>(context, const CatalogPage(onSale: true)),
        ),
        ProductRail(
          title: 'Bán chạy',
          icon: Icons.local_fire_department_outlined,
          load: () => api.products(const {'sort_by': 'sold_desc'}, 1, 10),
          onSeeAll: () =>
              openPage<void>(context, const CatalogPage(sort: 'sold_desc')),
        ),
        const SectionTitle('Gợi ý hôm nay', Icons.auto_awesome_outlined),
      ],
    );
  }
}

class MarketBanners extends StatefulWidget {
  const MarketBanners({super.key});
  @override
  State<MarketBanners> createState() => _MarketBannersState();
}

class _MarketBannersState extends State<MarketBanners> {
  int _index = 0;
  static const _banners = [
    (
      'Mua sắm\nan tâm',
      'Giữ tiền đến khi nhận',
      Icons.verified_user_outlined,
      Color(0xFF0A4436),
      Color(0xFF167B5D),
      Color(0xFFBCF2CA),
    ),
    (
      'Giá tốt\nmỗi ngày',
      'Xem sản phẩm đang giảm',
      Icons.local_offer_outlined,
      Color(0xFF49341E),
      Color(0xFF855227),
      Color(0xFFFFDE9F),
    ),
    (
      'Tìm món\nbạn cần',
      'Khám phá các danh mục',
      Icons.shopping_basket_outlined,
      Color(0xFF173D45),
      Color(0xFF296671),
      Color(0xFFD0F2F3),
    ),
  ];

  @override
  Widget build(BuildContext context) => Column(
    children: [
      SizedBox(
        height: 155,
        child: PageView.builder(
          itemCount: _banners.length,
          onPageChanged: (index) => setState(() => _index = index),
          itemBuilder: (context, index) {
            final (title, subtitle, icon, first, last, accent) =
                _banners[index];
            return Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Material(
                borderRadius: BorderRadius.circular(21),
                clipBehavior: Clip.antiAlias,
                child: Ink(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      colors: [first, last],
                      begin: Alignment.centerLeft,
                      end: Alignment.bottomRight,
                    ),
                  ),
                  child: InkWell(
                    onTap: index == 0
                        ? null
                        : () => openPage<void>(
                            context,
                            index == 1
                                ? const CatalogPage(onSale: true)
                                : const CategoryPage(),
                          ),
                    child: Stack(
                      children: [
                        Positioned(
                          right: -24,
                          top: -32,
                          child: Container(
                            width: 181,
                            height: 181,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: accent.withValues(alpha: .27),
                                width: 22,
                              ),
                            ),
                          ),
                        ),
                        Positioned(
                          right: 22,
                          bottom: 32,
                          child: Icon(icon, size: 72, color: accent),
                        ),
                        Padding(
                          padding: const EdgeInsets.fromLTRB(20, 16, 108, 14),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                title,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontSize: 30,
                                  height: 1.02,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: -.6,
                                ),
                              ),
                              const Spacer(),
                              Text(
                                subtitle,
                                maxLines: 2,
                                style: TextStyle(
                                  color: accent,
                                  fontSize: 13,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            );
          },
        ),
      ),
      const SizedBox(height: 8),
      Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          for (var index = 0; index < _banners.length; index++)
            AnimatedContainer(
              duration: const Duration(milliseconds: 180),
              margin: const EdgeInsets.symmetric(horizontal: 3),
              width: _index == index ? 17 : 6,
              height: 6,
              decoration: BoxDecoration(
                color: _index == index ? forest : const Color(0xFFBED4C7),
                borderRadius: BorderRadius.circular(6),
              ),
            ),
        ],
      ),
    ],
  );
}

class CategoryTiles extends StatelessWidget {
  const CategoryTiles({super.key, this.full = false});
  final bool full;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(horizontal: 12),
    child: GridView.count(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      crossAxisCount: full ? 2 : 4,
      mainAxisExtent: full ? 116 : 90,
      crossAxisSpacing: 6,
      mainAxisSpacing: 6,
      children: [
        for (final (category, label, icon, color) in categories)
          Material(
            color: full ? Colors.white : Colors.transparent,
            borderRadius: BorderRadius.circular(14),
            child: InkWell(
              borderRadius: BorderRadius.circular(14),
              onTap: () =>
                  openPage<void>(context, CatalogPage(category: category)),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Container(
                    width: 46,
                    height: 46,
                    decoration: BoxDecoration(
                      color: color,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Icon(icon, color: ink, size: 23),
                  ),
                  const SizedBox(height: 5),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 4),
                    child: Text(
                      full ? category : label,
                      textAlign: TextAlign.center,
                      maxLines: 2,
                      style: TextStyle(
                        fontSize: full ? 13 : 11,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
      ],
    ),
  );
}

class CategoryPage extends StatelessWidget {
  const CategoryPage({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Danh mục'),
      actions: const [CartAction()],
    ),
    body: const SingleChildScrollView(
      padding: EdgeInsets.only(top: 12),
      child: CategoryTiles(full: true),
    ),
  );
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.title, this.icon, {super.key, this.onSeeAll});
  final String title;
  final IconData icon;
  final VoidCallback? onSeeAll;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(13, 13, 8, 5),
    child: Row(
      children: [
        Icon(icon, color: forest, size: 23),
        const SizedBox(width: 7),
        Expanded(
          child: Text(
            title,
            style: const TextStyle(
              fontSize: 19,
              fontWeight: FontWeight.w800,
              color: ink,
            ),
          ),
        ),
        if (onSeeAll != null)
          TextButton(onPressed: onSeeAll, child: const Text('Xem tất cả')),
      ],
    ),
  );
}

class ProductRail extends StatelessWidget {
  const ProductRail({
    super.key,
    required this.title,
    required this.icon,
    required this.load,
    required this.onSeeAll,
  });
  final String title;
  final IconData icon;
  final Future<List<Product>> Function() load;
  final VoidCallback onSeeAll;

  @override
  Widget build(BuildContext context) => Column(
    children: [
      SectionTitle(title, icon, onSeeAll: onSeeAll),
      SizedBox(
        height: 244,
        child: ResourcePage<List<Product>>(
          load: load,
          builder: (products, _) => products.isEmpty
              ? const EmptyPanel('Chưa có sản phẩm.')
              : ListView.separated(
                  padding: const EdgeInsets.symmetric(horizontal: 12),
                  scrollDirection: Axis.horizontal,
                  itemCount: products.length,
                  separatorBuilder: (_, _) => const SizedBox(width: 8),
                  itemBuilder: (context, i) => SizedBox(
                    width: 151,
                    child: ProductCard(
                      products[i],
                      onTap: () => showProduct(context, products[i].id),
                    ),
                  ),
                ),
        ),
      ),
    ],
  );
}

class ProductFeed extends StatefulWidget {
  const ProductFeed({super.key, required this.load, this.leading = const []});
  final Future<List<Product>> Function(int page) load;
  final List<Widget> leading;

  @override
  State<ProductFeed> createState() => _ProductFeedState();
}

class _ProductFeedState extends State<ProductFeed> {
  final _scroll = ScrollController();
  final _products = <Product>[];
  int _page = 1;
  int _revision = 0;
  bool _busy = false;
  bool _more = true;
  Object? _error;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(() {
      if (_scroll.position.extentAfter < 480 && _error == null) {
        unawaited(_next());
      }
    });
    unawaited(_next());
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _refresh() {
    _revision++;
    setState(() {
      _products.clear();
      _page = 1;
      _more = true;
      _busy = false;
    });
    return _next();
  }

  Future<void> _next() async {
    if (_busy || !_more) return;
    final revision = _revision;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final products = await widget.load(_page);
      if (!mounted || revision != _revision) return;
      setState(() {
        _products.addAll(products);
        _more = products.length >= 20;
        _page++;
      });
    } catch (error) {
      if (mounted && revision == _revision) setState(() => _error = error);
    } finally {
      if (mounted && revision == _revision) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => RefreshIndicator(
    onRefresh: _refresh,
    child: CustomScrollView(
      controller: _scroll,
      physics: const AlwaysScrollableScrollPhysics(),
      slivers: [
        SliverList(
          delegate: SliverChildListDelegate([
            for (final child in widget.leading)
              KeyedSubtree(
                key: ValueKey((
                  child.runtimeType,
                  child is ProductRail ? child.title : '',
                  _revision,
                )),
                child: child,
              ),
          ]),
        ),
        SliverPadding(
          padding: const EdgeInsets.fromLTRB(12, 6, 12, 8),
          sliver: SliverGrid.builder(
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 2,
              crossAxisSpacing: 8,
              mainAxisSpacing: 8,
              mainAxisExtent: 261,
            ),
            itemCount: _products.length,
            itemBuilder: (context, index) => ProductCard(
              _products[index],
              onTap: () => showProduct(context, _products[index].id),
            ),
          ),
        ),
        SliverToBoxAdapter(
          child: switch ((_busy, _error, _products.isEmpty)) {
            (true, _, _) => const Padding(
              padding: EdgeInsets.all(22),
              child: Center(child: CircularProgressIndicator()),
            ),
            (_, final Object error, _) => EmptyPanel(
              errorText(error),
              retry: _next,
            ),
            (_, _, true) => const EmptyPanel('Chưa tìm thấy sản phẩm.'),
            _ => const SizedBox(height: 12),
          },
        ),
      ],
    ),
  );
}

const sorts = {
  'sold_desc': 'Bán chạy',
  'rating_desc': 'Đánh giá',
  'discount_desc': 'Giảm nhiều',
  'distance': 'Gần tôi',
  'price_asc': 'Giá thấp đến cao',
  'price_desc': 'Giá cao đến thấp',
};

class CatalogPage extends StatefulWidget {
  const CatalogPage({
    super.key,
    this.query,
    this.category,
    this.shopId,
    this.onSale = false,
    this.sort,
  });
  final String? query, category, sort;
  final int? shopId;
  final bool onSale;

  @override
  State<CatalogPage> createState() => _CatalogPageState();
}

class _CatalogPageState extends State<CatalogPage> {
  late String _sort =
      widget.sort ?? (widget.onSale ? 'discount_desc' : 'sold_desc');
  (String, String) _prices = ('', '');

  Future<void> _filter() async {
    final prices = await showDialog<(String, String)>(
      context: context,
      builder: (_) => _PriceFilter(_prices),
    );
    if (mounted && prices != null) setState(() => _prices = prices);
  }

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    final shopId = widget.shopId;
    final title =
        widget.query ??
        widget.category ??
        (shopId != null
            ? 'Gian hàng'
            : widget.onSale
            ? 'Giảm giá hôm nay'
            : 'Sản phẩm');
    return Scaffold(
      appBar: AppBar(title: Text(title), actions: const [CartAction()]),
      body: Column(
        children: [
          if (shopId != null)
            ResourcePage<Json>(
              load: () => api.get('/api/discovery/shops/$shopId', auth: false),
              builder: (shop, _) => ListTile(
                leading: const CircleAvatar(
                  child: Icon(Icons.storefront_outlined),
                ),
                title: Text(string(shop, 'shop_name')),
                subtitle: Text(
                  '${string(shop, 'location')} · ★ ${number(shop, 'avg_rating')} · ${number(shop, 'product_count')} sản phẩm',
                ),
              ),
            ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: [
                Expanded(
                  child: DropdownButton<String>(
                    value: _sort,
                    isExpanded: true,
                    isDense: false,
                    items: [
                      for (final sort in sorts.entries)
                        DropdownMenuItem(
                          value: sort.key,
                          child: Text(sort.value),
                        ),
                    ],
                    onChanged: (value) {
                      if (value != null) setState(() => _sort = value);
                    },
                  ),
                ),
                TextButton.icon(
                  onPressed: _filter,
                  icon: const Icon(Icons.tune),
                  label: Text(
                    _prices == ('', '') ? 'Khoảng giá' : 'Đã lọc giá',
                  ),
                ),
              ],
            ),
          ),
          if (_sort == 'distance')
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 5),
              child: Text('Tính từ vị trí mẫu tại Hà Nội'),
            ),
          Expanded(
            child: ProductFeed(
              key: ValueKey((api.server, _sort, _prices)),
              load: (page) => api.products(
                {
                  'sort_by': _sort,
                  'q': ?widget.query,
                  'category': ?widget.category,
                  if (shopId != null) 'shop_id': '$shopId',
                  if (widget.onSale) 'on_sale': 'true',
                  if (_prices.$1.isNotEmpty) 'min_price': _prices.$1,
                  if (_prices.$2.isNotEmpty) 'max_price': _prices.$2,
                },
                page,
                20,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _PriceFilter extends StatefulWidget {
  const _PriceFilter(this.values);
  final (String, String) values;
  @override
  State<_PriceFilter> createState() => _PriceFilterState();
}

class _PriceFilterState extends State<_PriceFilter> {
  late final _min = TextEditingController(text: widget.values.$1);
  late final _max = TextEditingController(text: widget.values.$2);
  String? _error;

  @override
  void dispose() {
    _min.dispose();
    _max.dispose();
    super.dispose();
  }

  void _apply() {
    final min = _min.text.trim();
    final max = _max.text.trim();
    final low = min.isEmpty ? 0 : int.tryParse(min);
    final high = max.isEmpty ? null : int.tryParse(max);
    if (low == null ||
        low < 0 ||
        (max.isNotEmpty && (high == null || high < low))) {
      setState(() => _error = 'Vui lòng nhập khoảng giá hợp lệ.');
      return;
    }
    Navigator.pop(context, (min, max));
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Khoảng giá (₫)'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          controller: _min,
          keyboardType: TextInputType.number,
          decoration: const InputDecoration(labelText: 'Giá thấp nhất'),
        ),
        const SizedBox(height: 8),
        TextField(
          controller: _max,
          keyboardType: TextInputType.number,
          decoration: InputDecoration(
            labelText: 'Giá cao nhất',
            errorText: _error,
          ),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context, ('', '')),
        child: const Text('Xóa lọc'),
      ),
      FilledButton(onPressed: _apply, child: const Text('Áp dụng')),
    ],
  );
}

class SearchPage extends StatefulWidget {
  const SearchPage({super.key});

  @override
  State<SearchPage> createState() => _SearchPageState();
}

class _SearchPageState extends State<SearchPage> {
  Timer? _timer;
  final _text = TextEditingController();
  List<Json> _results = [];
  Object? _error;
  bool _busy = false;

  @override
  void dispose() {
    _timer?.cancel();
    _text.dispose();
    super.dispose();
  }

  void _suggest(String value) {
    _timer?.cancel();
    final query = value.trim();
    final api = MarketScope.of(context).api!;
    setState(() {
      _error = null;
      _results = [];
      _busy = query.isNotEmpty;
    });
    if (query.isEmpty) return;
    _timer = Timer(const Duration(milliseconds: 300), () async {
      try {
        final results = await api.list(
          '/api/discovery/suggestions',
          auth: false,
          query: {'q': query},
        );
        if (!mounted || _text.text.trim() != query) return;
        setState(() {
          _results = results;
          _busy = false;
        });
      } catch (error) {
        if (mounted && _text.text.trim() == query) {
          setState(() {
            _error = error;
            _busy = false;
          });
        }
      }
    });
  }

  void _search(String value) {
    final query = value.trim();
    if (query.isEmpty) return;
    FocusScope.of(context).unfocus();
    openPage<void>(context, CatalogPage(query: query));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: TextField(
        controller: _text,
        autofocus: true,
        onChanged: _suggest,
        onSubmitted: _search,
        textInputAction: TextInputAction.search,
        decoration: const InputDecoration(
          hintText: 'Tìm sản phẩm, gian hàng',
          isDense: true,
        ),
      ),
      actions: [
        IconButton(
          onPressed: () => _search(_text.text),
          tooltip: 'Tìm kiếm',
          icon: const Icon(Icons.search),
        ),
      ],
    ),
    body: _busy
        ? const Center(child: CircularProgressIndicator())
        : _error != null
        ? EmptyPanel(errorText(_error), retry: () => _suggest(_text.text))
        : _results.isEmpty
        ? const EmptyPanel('Nhập từ khóa để tìm sản phẩm.', icon: Icons.search)
        : ListView.builder(
            itemCount: _results.length,
            itemBuilder: (context, i) {
              final item = _results[i];
              final type = string(item, 'type');
              final label = string(item, 'text');
              return ListTile(
                leading: Icon(switch (type) {
                  'shop' => Icons.storefront,
                  'category' => Icons.category_outlined,
                  _ => Icons.search,
                }),
                title: Text(label),
                onTap: () {
                  FocusScope.of(context).unfocus();
                  switch (type) {
                    case 'shop':
                      showShop(context, number(item, 'id').toInt());
                    case 'category':
                      openPage<void>(context, CatalogPage(category: label));
                    default:
                      showProduct(context, number(item, 'id').toInt());
                  }
                },
              );
            },
          ),
  );
}

class ProductPage extends StatelessWidget {
  const ProductPage(this.id, {super.key});
  final int id;

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return ResourcePage<Product>(
      load: () => api.product(id),
      builder: (product, refresh) => _ProductDetail(product, refresh),
    ).withProductScaffold();
  }
}

extension on Widget {
  Widget withProductScaffold() => Scaffold(
    appBar: AppBar(
      title: const Text('Chi tiết sản phẩm'),
      actions: const [CartAction()],
    ),
    body: this,
  );
}

class _ProductDetail extends StatefulWidget {
  const _ProductDetail(this.product, this.refresh);
  final Product product;
  final Future<void> Function() refresh;

  @override
  State<_ProductDetail> createState() => _ProductDetailState();
}

class _ProductDetailState extends State<_ProductDetail> {
  int _quantity = 1;
  int _image = 0;

  @override
  Widget build(BuildContext context) {
    final p = widget.product;
    final cart = MarketScope.of(context).cart;
    final images = p.images.isEmpty ? <String?>[null] : p.images;
    final reviews = objects(p.json['reviews']);
    return Column(
      children: [
        Expanded(
          child: RefreshIndicator(
            onRefresh: widget.refresh,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              children: [
                AspectRatio(
                  aspectRatio: 1.16,
                  child: Stack(
                    fit: StackFit.expand,
                    children: [
                      PageView.builder(
                        itemCount: images.length,
                        onPageChanged: (i) => setState(() => _image = i),
                        itemBuilder: (_, i) =>
                            MarketImage(images[i], fit: BoxFit.contain),
                      ),
                      Positioned(
                        right: 12,
                        bottom: 12,
                        child: Chip(
                          label: Text('${_image + 1}/${images.length}'),
                        ),
                      ),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: 8,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Price(p, large: true),
                          if (p.discount > 0)
                            Chip(
                              label: Text('Giảm ${p.discount}%'),
                              backgroundColor: amber,
                            ),
                        ],
                      ),
                      const SizedBox(height: 6),
                      Text(
                        p.name,
                        style: const TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 22,
                        ),
                      ),
                      const SizedBox(height: 7),
                      Text(
                        '★ ${p.rating.toStringAsFixed(1)} · ${number(p.json, 'review_count')} đánh giá · Đã bán ${p.sold}',
                        style: const TextStyle(color: ochre),
                      ),
                      const SizedBox(height: 9),
                      const TrustTag(),
                      const Divider(height: 24),
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(
                          Icons.local_shipping_outlined,
                          color: forest,
                        ),
                        title: const Text('Vận chuyển'),
                        subtitle: Text(
                          'Gửi từ ${string(p.json, 'shop_location', p.shop)}. Phí giao tính theo gian hàng trong giỏ.',
                        ),
                      ),
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(
                          Icons.storefront_outlined,
                          color: forest,
                        ),
                        title: Text(p.shop),
                        subtitle: const Text('Xem gian hàng'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => showShop(context, p.shopId),
                      ),
                      const Divider(height: 20),
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              p.stock > 0
                                  ? 'Còn ${p.stock} sản phẩm'
                                  : 'Hết hàng',
                            ),
                          ),
                          QuantityPicker(
                            value: _quantity,
                            max: p.stock,
                            onChanged: (value) =>
                                setState(() => _quantity = value),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      const Text(
                        'Mô tả sản phẩm',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 17,
                        ),
                      ),
                      const SizedBox(height: 7),
                      Text(string(p.json, 'description', 'Chưa có mô tả.')),
                      const SizedBox(height: 18),
                      const Text(
                        'Đánh giá sản phẩm',
                        style: TextStyle(
                          fontWeight: FontWeight.w800,
                          fontSize: 17,
                        ),
                      ),
                      if (reviews.isEmpty)
                        const Padding(
                          padding: EdgeInsets.only(top: 8),
                          child: Text('Chưa có nhận xét.'),
                        ),
                      for (final review in reviews)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          leading: const Icon(Icons.star, color: ochre),
                          title: Text(
                            '${number(review, 'rating')}/5 · ${string(review, 'buyer_name', 'Người mua')}',
                          ),
                          subtitle: Text(string(review, 'comment')),
                        ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 6, 12, 8),
            child: Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    onPressed: p.stock <= 0
                        ? null
                        : () {
                            cart.add(p, _quantity);
                            message(context, 'Đã cập nhật giỏ hàng.');
                          },
                    child: const Text('Thêm vào giỏ'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton(
                    onPressed: p.stock <= 0
                        ? null
                        : () =>
                              startCheckout(context, [CartLine(p, _quantity)]),
                    child: const Text('Mua ngay'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
