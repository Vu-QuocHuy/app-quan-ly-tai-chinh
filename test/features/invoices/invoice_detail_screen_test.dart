import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/providers/app_providers.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';
import 'package:hoadon_insight/features/invoices/presentation/invoice_detail_screen.dart';

InvoiceEntity _invoice({String? address, bool withLines = false}) {
  final now = DateTime(2026, 8, 20);
  return InvoiceEntity(
    id: 'detail-1',
    sellerName: 'Cửa hàng An An',
    sellerAddress: address,
    issuedAt: now,
    currencyCode: 'VND',
    subtotalMinor: 100000,
    taxMinor: 0,
    totalMinor: 100000,
    sourceType: InvoiceSourceType.imageOcr,
    status: InvoiceStatus.confirmed,
    categoryId: 'food',
    createdAt: now,
    updatedAt: now,
    lines: withLines
        ? const [
            InvoiceLineEntity(
              id: 'line-1',
              description: 'Cà phê sữa đá',
              totalMinor: 100000,
              categoryId: 'food',
            ),
          ]
        : const [],
  );
}

Widget _app(InvoiceEntity invoice) => ProviderScope(
  overrides: [
    invoiceDetailProvider('detail-1').overrideWith((ref) async => invoice),
    categoriesProvider.overrideWith(
      (ref) => Stream.value(const [
        CategoryEntity(
          id: 'food',
          name: 'Ăn uống',
          iconName: 'restaurant',
          colorValue: 0xFF4C7A5A,
        ),
      ]),
    ),
  ],
  child: MaterialApp(
    locale: const Locale('vi'),
    supportedLocales: const [Locale('vi'), Locale('en')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    home: const InvoiceDetailScreen(invoiceId: 'detail-1'),
  ),
);

void main() {
  testWidgets('shows the seller address when present', (tester) async {
    await tester.pumpWidget(_app(_invoice(address: '12 Lê Lợi, Quận 1')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('invoice-detail-address')), findsOneWidget);
    expect(find.text('12 Lê Lợi, Quận 1'), findsOneWidget);
  });

  testWidgets('hides the address row for invoices without one', (tester) async {
    await tester.pumpWidget(_app(_invoice()));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('invoice-detail-address')), findsNothing);
  });

  testWidgets('still lists stored line items of existing invoices', (
    tester,
  ) async {
    await tester.pumpWidget(_app(_invoice(withLines: true)));
    await tester.pumpAndSettle();

    expect(find.text('Hàng hóa, dịch vụ'), findsOneWidget);
    expect(find.text('Cà phê sữa đá'), findsOneWidget);
  });
}
