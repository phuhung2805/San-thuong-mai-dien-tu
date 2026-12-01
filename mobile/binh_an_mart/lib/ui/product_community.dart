import 'package:flutter/material.dart';

import '../market_models.dart';
import '../market_scope.dart';
import 'market_widgets.dart';

Future<String?> _textDialog(BuildContext context, String title, String field) {
  var result = '';
  return showDialog<String>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: TextField(
        autofocus: true,
        maxLength: 2000,
        maxLines: 3,
        decoration: InputDecoration(labelText: field),
        onChanged: (value) => result = value.trim(),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Hủy'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(context, result),
          child: const Text('Gửi'),
        ),
      ],
    ),
  );
}

Future<void> _report(BuildContext context, String kind, int id) async {
  final scope = MarketScope.of(context);
  if (scope.session == null && !await scope.login()) return;
  if (!context.mounted) return;
  final reason = await _textDialog(
    context,
    'Báo cáo nội dung',
    'Lý do báo cáo',
  );
  if (reason == null || reason.isEmpty || !context.mounted) return;
  try {
    await MarketScope.of(context).api!
        .post('/api/reports/$kind/$id', {'reason': reason});
    if (context.mounted) message(context, 'Đã gửi báo cáo.');
  } catch (error) {
    if (context.mounted) message(context, errorText(error));
  }
}

class ProductReview extends StatelessWidget {
  const ProductReview(this.review, {super.key});
  final Json review;

  @override
  Widget build(BuildContext context) => ListTile(
    contentPadding: EdgeInsets.zero,
    leading: const Icon(Icons.star, color: ochre),
    title: Text(
      '${number(review, 'rating')}/5 · ${string(review, 'buyer_name', 'Người mua')}',
    ),
    subtitle: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(string(review, 'comment')),
        Wrap(
          spacing: 6,
          children: [
            for (final url
                in (review['photo_urls'] as List? ?? []).whereType<String>())
              SizedBox(width: 72, height: 72, child: MarketImage(url)),
          ],
        ),
        TextButton(
          onPressed: () =>
              _report(context, 'review', number(review, 'id').toInt()),
          child: const Text('Báo cáo đánh giá'),
        ),
      ],
    ),
  );
}

class ProductQuestions extends StatelessWidget {
  const ProductQuestions(this.id, {super.key});
  final int id;

  Future<void> _ask(BuildContext context) async {
    final scope = MarketScope.of(context);
    if (scope.session?.role != 'Buyer' && !await scope.login()) return;
    if (!context.mounted) return;
    final question = await _textDialog(context, 'Hỏi Shop', 'Câu hỏi của bạn');
    if (question == null || question.isEmpty || !context.mounted) return;
    try {
      final row = await MarketScope.of(context).api!
          .post('/api/products/$id/questions', {'question': question});
      if (context.mounted) {
        message(
          context,
          row['moderation_status'] == 'PENDING'
              ? 'Câu hỏi đang chờ duyệt.'
              : 'Đã gửi câu hỏi đến Shop.',
        );
      }
    } catch (error) {
      if (context.mounted) message(context, errorText(error));
    }
  }

  @override
  Widget build(BuildContext context) {
    final api = MarketScope.of(context).api!;
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: const Text(
        'Hỏi đáp về sản phẩm',
        style: TextStyle(fontWeight: FontWeight.bold),
      ),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ResourcePage<List<Json>>(
          load: () => api.list('/api/products/$id/questions', auth: false),
          builder: (questions, _) => Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (questions.isEmpty)
                const Text('Chưa có câu hỏi được trả lời.'),
              for (final question in questions)
                ListTile(
                  title: Text(string(question, 'question')),
                  subtitle: Text('Shop trả lời: ${string(question, 'answer')}'),
                  trailing: IconButton(
                    tooltip: 'Báo cáo câu hỏi',
                    icon: const Icon(Icons.flag_outlined),
                    onPressed: () => _report(
                      context,
                      'question',
                      number(question, 'id').toInt(),
                    ),
                  ),
                ),
            ],
          ),
        ),
        TextButton(
          onPressed: () => _ask(context),
          child: const Text('Đặt câu hỏi'),
        ),
      ],
    );
  }
}
