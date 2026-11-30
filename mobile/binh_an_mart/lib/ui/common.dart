import 'package:flutter/material.dart';

class MessagePanel extends StatelessWidget {
  const MessagePanel(
    this.message, {
    super.key,
    this.error = false,
    this.warning = false,
  });

  final String message;
  final bool error;
  final bool warning;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return Semantics(
      liveRegion: true,
      child: Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          color: error ? colors.errorContainer : colors.primaryContainer,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              warning
                  ? Icons.gpp_maybe_outlined
                  : error
                  ? Icons.error_outline
                  : Icons.info_outline,
              color: error
                  ? colors.onErrorContainer
                  : colors.onPrimaryContainer,
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Text(
                message,
                style: TextStyle(
                  color: error
                      ? colors.onErrorContainer
                      : colors.onPrimaryContainer,
                  fontWeight: warning ? FontWeight.bold : FontWeight.w500,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
