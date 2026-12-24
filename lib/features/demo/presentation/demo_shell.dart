import 'package:flutter/material.dart';

import '../domain/demo_variant.dart';

/// Names the version above the app. Only for the two browser windows shown side
/// by side; on the phone the app looks exactly like the normal one.
class DemoShell extends StatelessWidget {
  const DemoShell({super.key, required this.variant, required this.child});

  final DemoVariant variant;
  final Widget child;

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Material(
        color: switch (variant) {
          DemoVariant.before => const Color(0xFF616161),
          DemoVariant.after => const Color(0xFF1B7D46),
        },
        child: SizedBox(
          height: 36,
          width: double.infinity,
          child: Center(
            child: Text(
              variant.title,
              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                color: Colors.white,
                fontWeight: FontWeight.w700,
              ),
            ),
          ),
        ),
      ),
      Expanded(child: child),
    ],
  );
}
