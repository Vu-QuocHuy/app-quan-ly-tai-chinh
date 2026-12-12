import 'package:flutter_localizations/flutter_localizations.dart';
import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:hoadon_insight/app/theme/finance_colors.dart';
import 'package:hoadon_insight/core/providers/app_providers.dart';
import 'package:hoadon_insight/features/ingestion/domain/invoice_validator.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_repository.dart';
import 'package:hoadon_insight/features/review/presentation/review_invoice_screen.dart';

void main() {
  testWidgets('shows OCR consistency warnings before the user saves', (
    tester,
  ) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'ocr-draft',
      sellerName: 'Cửa hàng',
      issuedAt: now,
      currencyCode: 'VND',
      subtotalMinor: 200000,
      taxMinor: 0,
      totalMinor: 200000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
      lines: const [
        InvoiceLineEntity(
          id: 'line-1',
          description: 'Mặt hàng',
          quantity: 1,
          unitPriceMinor: 90000,
          totalMinor: 90000,
        ),
      ],
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          categoriesProvider.overrideWith((ref) => Stream.value(const [])),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      ),
    );

    expect(
      find.textContaining('Tổng các dòng hàng chưa khớp với tiền trước thuế.'),
      findsOneWidget,
    );
    expect(find.text('Thuế suất'), findsNothing);
    expect(find.widgetWithText(TextFormField, 'Thuế'), findsOneWidget);
    expect(find.widgetWithText(TextFormField, 'Giảm giá'), findsOneWidget);
  });

  testWidgets(
    'highlights a date the rules rejected and still lets it be fixed',
    (tester) async {
      final future = DateTime.now().add(const Duration(days: 40));
      final invoice = const InvoiceValidator().applyRuleConfidence(
        InvoiceEntity(
          id: 'ocr-future-date',
          sellerName: 'Cửa hàng',
          issuedAt: future,
          currencyCode: 'VND',
          subtotalMinor: 100000,
          taxMinor: 0,
          totalMinor: 100000,
          sourceType: InvoiceSourceType.imageOcr,
          status: InvoiceStatus.needsReview,
          createdAt: DateTime.now(),
          updatedAt: DateTime.now(),
          evidence: const [
            FieldEvidenceEntity(
              id: 'e-total',
              fieldName: 'totalMinor',
              normalizedValue: '100000',
              source: InvoiceSourceType.imageOcr,
              confidence: 0.75,
            ),
          ],
        ),
      );

      final repository = _RecordingInvoiceRepository();
      await tester.pumpWidget(_reviewApp(invoice, repository: repository));
      await tester.pumpAndSettle();

      expect(
        find.descendant(
          of: find.byKey(const Key('invoice-date-field')),
          matching: find.textContaining('Độ tin cậy thấp'),
        ),
        findsOneWidget,
      );

      await tester.ensureVisible(find.byKey(const Key('invoice-date-field')));
      await tester.tap(find.byKey(const Key('invoice-date-field')));
      await tester.pumpAndSettle();

      expect(tester.takeException(), isNull);
      expect(find.byType(DatePickerDialog), findsOneWidget);

      await tester.tap(find.text('OK'));
      await tester.pumpAndSettle();
      expect(
        find.descendant(
          of: find.byKey(const Key('invoice-date-field')),
          matching: find.textContaining('Độ tin cậy thấp'),
        ),
        findsNothing,
      );

      await tester.ensureVisible(
        find.byKey(const Key('confirm-invoice-button')),
      );
      await tester.tap(find.byKey(const Key('confirm-invoice-button')));
      await tester.pumpAndSettle();

      final saved = repository.savedInvoice!;
      expect(saved.issuedAt!.isAfter(DateTime.now()), isFalse);
      final dateEvidence = saved.evidence.singleWhere(
        (item) => item.fieldName == InvoiceValidator.dateFieldName,
      );
      expect(dateEvidence.correctedByUser, isTrue);
      expect(
        dateEvidence.normalizedValue,
        InvoiceValidator.dateEvidenceValue(saved.issuedAt),
      );
    },
  );

  testWidgets('colors a low-confidence money field as a warning', (
    tester,
  ) async {
    final invoice = InvoiceEntity(
      id: 'ocr-low-total',
      sellerName: 'Cửa hàng',
      issuedAt: DateTime(2026, 8, 20),
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 0,
      totalMinor: 110000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      createdAt: DateTime(2026, 8, 20),
      updatedAt: DateTime(2026, 8, 20),
      evidence: const [
        FieldEvidenceEntity(
          id: 'e-total',
          fieldName: 'totalMinor',
          normalizedValue: '110000',
          source: InvoiceSourceType.imageOcr,
          confidence: 0.5,
        ),
      ],
    );

    await tester.pumpWidget(_reviewApp(invoice));
    await tester.pumpAndSettle();

    InputDecoration decorationOf(String label) => tester
        .widget<TextField>(
          find.descendant(
            of: find.widgetWithText(TextFormField, label),
            matching: find.byType(TextField),
          ),
        )
        .decoration!;

    final flagged = decorationOf('Tổng thanh toán *');
    expect(flagged.helperStyle?.color, AppFinanceColors.light.budgetWarn.color);
    expect(flagged.enabledBorder, isNotNull);
    expect(decorationOf('Thuế').helperStyle, isNull);
  });

  testWidgets('rejects fractional đồng in OCR review', (tester) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'ocr-decimal-draft',
      sellerName: 'Cửa hàng',
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 0,
      totalMinor: 100000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
    );
    final repository = _RecordingInvoiceRepository();
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          invoiceRepositoryProvider.overrideWithValue(repository),
          categoriesProvider.overrideWith((ref) => Stream.value(const [])),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final totalField = find.widgetWithText(TextFormField, 'Tổng thanh toán *');
    expect(
      tester
          .widget<TextField>(
            find.descendant(of: totalField, matching: find.byType(TextField)),
          )
          .keyboardType,
      const TextInputType.numberWithOptions(decimal: false),
    );
    await tester.enterText(totalField, '12,5');
    await tester.ensureVisible(find.byKey(const Key('confirm-invoice-button')));
    await tester.tap(find.byKey(const Key('confirm-invoice-button')));
    await tester.pumpAndSettle();

    expect(find.text('Số tiền không hợp lệ.'), findsWidgets);
    expect(repository.savedInvoice, isNull);
  });

  testWidgets('maps unavailable OCR categories to Khác before saving', (
    tester,
  ) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'unknown-category-draft',
      sellerName: 'Cửa hàng',
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 0,
      totalMinor: 100000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      categoryId: 'category-from-model-that-no-longer-exists',
      createdAt: now,
      updatedAt: now,
      lines: const [
        InvoiceLineEntity(
          id: 'line-1',
          description: 'Mặt hàng',
          totalMinor: 100000,
          categoryId: 'unknown-line-category',
        ),
      ],
    );

    final repository = _RecordingInvoiceRepository();
    final router = GoRouter(
      initialLocation: '/home',
      routes: [
        GoRoute(
          path: '/home',
          builder: (context, state) => Scaffold(
            body: Center(
              child: TextButton(
                onPressed: () => context.push('/review'),
                child: const Text('Mở hóa đơn'),
              ),
            ),
          ),
        ),
        GoRoute(
          path: '/review',
          builder: (context, state) => ReviewInvoiceScreen(invoice: invoice),
        ),
      ],
    );
    addTearDown(router.dispose);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          invoiceRepositoryProvider.overrideWithValue(repository),
          categoriesProvider.overrideWith(
            (ref) => Stream.value([
              const CategoryEntity(
                id: 'other',
                name: 'Khác',
                iconName: 'category',
                colorValue: 0xFF64748B,
              ),
            ]),
          ),
        ],
        child: MaterialApp.router(routerConfig: router),
      ),
    );
    await tester.tap(find.text('Mở hóa đơn'));
    await tester.pumpAndSettle();
    // Một ô danh mục cho cả hóa đơn; không còn ô danh mục từng dòng.
    expect(find.text('Khác'), findsOneWidget);
    expect(find.byType(DropdownButtonFormField<String>), findsOneWidget);

    final discountField = find.widgetWithText(TextFormField, 'Giảm giá');
    await tester.ensureVisible(discountField);
    await tester.enterText(discountField, '5000');
    await tester.tap(find.byKey(const Key('confirm-invoice-button')));
    await tester.pumpAndSettle();

    expect(repository.savedInvoice?.categoryId, 'other');
    expect(repository.savedInvoice?.discountMinor, 5000);
    expect(repository.savedInvoice?.lines.single.categoryId, 'other');
  });

  testWidgets('asks before leaving after only a quantity edit', (tester) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'quantity-edit-draft',
      sellerName: 'Cửa hàng',
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 0,
      totalMinor: 100000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
      lines: const [
        InvoiceLineEntity(
          id: 'line-1',
          description: 'Mặt hàng',
          quantity: 1,
          unitPriceMinor: 100000,
          totalMinor: 100000,
        ),
      ],
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          categoriesProvider.overrideWith((ref) => Stream.value(const [])),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,

          home: Builder(
            builder: (context) => Scaffold(
              body: Center(
                child: TextButton(
                  onPressed: () => Navigator.of(context).push<void>(
                    MaterialPageRoute<void>(
                      builder: (_) => ReviewInvoiceScreen(invoice: invoice),
                    ),
                  ),
                  child: const Text('Mở hóa đơn'),
                ),
              ),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Mở hóa đơn'));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextFormField, 'Số lượng'), '2');
    await tester.pump();
    await tester.tap(find.byIcon(Icons.arrow_back));
    await tester.pumpAndSettle();

    expect(find.text('Bỏ các thay đổi?'), findsOneWidget);
  });

  testWidgets('confirms before removing a receipt line', (tester) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'line-delete-draft',
      sellerName: 'Cửa hàng',
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 0,
      totalMinor: 100000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
      lines: const [
        InvoiceLineEntity(
          id: 'line-1',
          description: 'Mặt hàng',
          quantity: 1,
          unitPriceMinor: 100000,
          totalMinor: 100000,
        ),
      ],
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          categoriesProvider.overrideWith((ref) => Stream.value(const [])),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final deleteButton = find.byTooltip('Xóa dòng 1');
    await tester.ensureVisible(deleteButton);
    await tester.tap(deleteButton);
    await tester.pumpAndSettle();
    expect(find.text('Xóa dòng hàng?'), findsOneWidget);

    await tester.tap(find.text('Hủy'));
    await tester.pumpAndSettle();
    expect(deleteButton, findsOneWidget);

    await tester.tap(deleteButton);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Xóa dòng'));
    await tester.pumpAndSettle();
    expect(deleteButton, findsNothing);
  });

  testWidgets('shows inline errors when required fields are invalid', (
    tester,
  ) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'draft',
      sellerName: '',
      currencyCode: 'VND',
      subtotalMinor: 0,
      taxMinor: 0,
      totalMinor: 0,
      sourceType: InvoiceSourceType.manual,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          categoriesProvider.overrideWith((ref) => Stream.value(const [])),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      ),
    );

    final saveButton = find.byKey(const Key('confirm-invoice-button'));
    tester.widget<FilledButton>(saveButton).onPressed?.call();
    await tester.pumpAndSettle();

    expect(find.text('Nội dung chi (tùy chọn)'), findsOneWidget);
    expect(find.text('Hãy nhập tên người bán.'), findsNothing);
    expect(find.text('Số tiền phải lớn hơn 0.'), findsWidgets);
  });

  testWidgets('saves a manual expense without a receipt or description', (
    tester,
  ) async {
    final date = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'manual-expense-draft',
      sellerName: '',
      currencyCode: 'VND',
      subtotalMinor: 0,
      taxMinor: 0,
      totalMinor: 0,
      sourceType: InvoiceSourceType.manual,
      status: InvoiceStatus.needsReview,
      createdAt: date,
      updatedAt: date,
    );
    final repository = _RecordingInvoiceRepository();
    final router = GoRouter(
      initialLocation: '/review',
      routes: [
        GoRoute(
          path: '/review',
          builder: (context, state) => ReviewInvoiceScreen(invoice: invoice),
        ),
      ],
    );
    addTearDown(router.dispose);

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          invoiceRepositoryProvider.overrideWithValue(repository),
          categoriesProvider.overrideWith(
            (ref) => Stream.value([
              const CategoryEntity(
                id: 'food',
                name: 'Ăn uống',
                iconName: 'restaurant',
                colorValue: 0xFF4C7A5A,
              ),
              const CategoryEntity(
                id: 'other',
                name: 'Khác',
                iconName: 'category',
                colorValue: 0xFF64748B,
              ),
            ]),
          ),
        ],
        child: MaterialApp.router(routerConfig: router),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Thêm khoản chi'), findsOneWidget);
    expect(find.text('Hàng hóa, dịch vụ'), findsNothing);
    expect(find.text('Tên người bán *'), findsNothing);
    await tester.enterText(
      find.widgetWithText(TextFormField, 'Số tiền *'),
      '25000',
    );
    await tester.tap(find.byKey(const Key('confirm-invoice-button')));
    await tester.pumpAndSettle();

    final saved = repository.savedInvoice!;
    expect(saved.sellerName, 'Khoản chi');
    expect(saved.issuedAt, date);
    expect(saved.totalMinor, 25000);
    expect(saved.subtotalMinor, 25000);
    expect(saved.taxMinor, 0);
    expect(saved.categoryId, 'other');
    expect(saved.lines, isEmpty);
    expect(saved.status, InvoiceStatus.confirmed);
  });

  testWidgets('creates and selects a custom expense category', (tester) async {
    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'custom-expense-draft',
      sellerName: '',
      currencyCode: 'VND',
      subtotalMinor: 0,
      taxMinor: 0,
      totalMinor: 0,
      sourceType: InvoiceSourceType.manual,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
    );
    final categories = <CategoryEntity>[
      const CategoryEntity(
        id: 'other',
        name: 'Khác',
        iconName: 'category',
        colorValue: 0xFF64748B,
      ),
    ];
    late final StreamController<List<CategoryEntity>> categoryStream;
    categoryStream = StreamController<List<CategoryEntity>>.broadcast(
      onListen: () => categoryStream.add(List.of(categories)),
    );
    addTearDown(categoryStream.close);
    final repository = _RecordingInvoiceRepository()
      ..onCategorySaved = (category) {
        categories.add(category);
        categoryStream.add(List.of(categories));
      };

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          invoiceRepositoryProvider.overrideWithValue(repository),
          categoriesProvider.overrideWith((ref) => categoryStream.stream),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Thêm loại khoản chi'));
    await tester.pumpAndSettle();
    await tester.enterText(
      find.byKey(const ValueKey('category-name-field')),
      'Cà phê',
    );
    await tester.tap(find.text('Lưu danh mục'));
    await tester.pumpAndSettle();

    final category = repository.savedCategory!;
    expect(category.name, 'Cà phê');
    expect(category.kind, CategoryKind.expense);
    expect(
      find.byKey(ValueKey('expense-category-${category.id}')),
      findsOneWidget,
    );
  });

  testWidgets('keeps manual invoices with tax in the expense flow', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(1440, 960));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final now = DateTime(2026, 8, 20);
    final invoice = InvoiceEntity(
      id: 'manual-expense-with-tax',
      sellerName: 'Quán ăn',
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 10000,
      totalMinor: 110000,
      sourceType: InvoiceSourceType.manual,
      status: InvoiceStatus.confirmed,
      createdAt: now,
      updatedAt: now,
    );

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          categoriesProvider.overrideWith((ref) => Stream.value(const [])),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Sửa khoản chi'), findsOneWidget);
    expect(find.textContaining('Dữ liệu OCR/AI'), findsNothing);
    expect(find.text('Thông tin khoản chi'), findsOneWidget);
    expect(find.text('Thông tin hóa đơn'), findsNothing);
    expect(find.text('Nơi chi *'), findsOneWidget);
    expect(find.text('Ngày lập hóa đơn'), findsNothing);
    expect(find.text('Hủy'), findsOneWidget);
    expect(find.text('Cập nhật khoản chi'), findsOneWidget);
    expect(find.widgetWithText(TextFormField, 'Thuế'), findsOneWidget);
    expect(
      tester.getRect(find.byKey(const Key('confirm-invoice-button'))).right,
      lessThan(1100),
    );
    expect(
      tester.getRect(find.byKey(const Key('confirm-invoice-button'))).bottom,
      greaterThan(900),
    );
  });

  InvoiceEntity ocrInvoice({
    String? address,
    List<InvoiceLineEntity> lines = const [],
    String? categoryId,
  }) {
    final now = DateTime(2026, 8, 20);
    return InvoiceEntity(
      id: 'ocr-4-fields',
      sellerName: 'Cửa hàng An An',
      sellerAddress: address,
      issuedAt: now,
      currencyCode: 'VND',
      subtotalMinor: 100000,
      taxMinor: 0,
      totalMinor: 100000,
      sourceType: InvoiceSourceType.imageOcr,
      status: InvoiceStatus.needsReview,
      categoryId: categoryId,
      createdAt: now,
      updatedAt: now,
      lines: lines,
    );
  }

  Widget app(InvoiceEntity invoice, _RecordingInvoiceRepository repository) =>
      ProviderScope(
        overrides: [
          invoiceRepositoryProvider.overrideWithValue(repository),
          categoriesProvider.overrideWith(
            (ref) => Stream.value(const [
              CategoryEntity(
                id: 'food',
                name: 'Ăn uống',
                iconName: 'restaurant',
                colorValue: 0xFF4C7A5A,
              ),
              CategoryEntity(
                id: 'other',
                name: 'Khác',
                iconName: 'category',
                colorValue: 0xFF64748B,
              ),
            ]),
          ),
        ],
        child: MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi'), Locale('en')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: ReviewInvoiceScreen(invoice: invoice),
        ),
      );

  testWidgets('shows, edits and saves the seller address', (tester) async {
    final repository = _RecordingInvoiceRepository();
    await tester.pumpWidget(
      app(ocrInvoice(address: '12 Lê Lợi, Quận 1'), repository),
    );
    await tester.pumpAndSettle();

    final field = find.byKey(const Key('seller-address-field'));
    expect(field, findsOneWidget);
    expect(find.text('12 Lê Lợi, Quận 1'), findsOneWidget);

    await tester.enterText(field, '34 Nguyễn Huệ, Quận 1');
    await tester.ensureVisible(find.byKey(const Key('confirm-invoice-button')));
    await tester.tap(find.byKey(const Key('confirm-invoice-button')));
    await tester.pumpAndSettle();
    expect(repository.savedInvoice?.sellerAddress, '34 Nguyễn Huệ, Quận 1');
  });

  testWidgets('clearing the address saves null', (tester) async {
    final repository = _RecordingInvoiceRepository();
    await tester.pumpWidget(
      app(ocrInvoice(address: '12 Lê Lợi, Quận 1'), repository),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('seller-address-field')), '  ');
    await tester.tap(find.byKey(const Key('confirm-invoice-button')));
    await tester.pumpAndSettle();
    expect(repository.savedInvoice?.sellerAddress, isNull);
  });

  testWidgets('a scanned invoice without lines has no line-items block', (
    tester,
  ) async {
    final repository = _RecordingInvoiceRepository();
    await tester.pumpWidget(app(ocrInvoice(), repository));
    await tester.pumpAndSettle();

    expect(find.text('Hàng hóa, dịch vụ'), findsNothing);
    expect(find.text('Thêm dòng hàng hóa'), findsNothing);
    // Chỉ còn một ô danh mục: của cả hóa đơn.
    expect(find.byType(DropdownButtonFormField<String>), findsOneWidget);
  });

  testWidgets(
    'existing lines stay visible without a per-line category picker or overflow',
    (tester) async {
      tester.view.physicalSize = const Size(320, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      final repository = _RecordingInvoiceRepository();
      await tester.pumpWidget(
        app(
          ocrInvoice(
            categoryId: 'food',
            lines: const [
              InvoiceLineEntity(
                id: 'legacy-line',
                description: 'Cà phê sữa đá',
                totalMinor: 100000,
                categoryId: 'food',
              ),
            ],
          ),
          repository,
        ),
      );
      await tester.pumpAndSettle();
      await tester.ensureVisible(find.text('Hàng hóa, dịch vụ'));

      expect(find.text('Hàng hóa, dịch vụ'), findsOneWidget);
      expect(find.text('Cà phê sữa đá'), findsOneWidget);
      expect(find.byType(DropdownButtonFormField<String>), findsOneWidget);
      expect(tester.takeException(), isNull);

      await tester.ensureVisible(
        find.byKey(const Key('confirm-invoice-button')),
      );
      await tester.tap(find.byKey(const Key('confirm-invoice-button')));
      await tester.pumpAndSettle();
      final saved = repository.savedInvoice!;
      expect(saved.lines.single.id, 'legacy-line');
      expect(saved.lines.single.categoryId, 'food');
      expect(saved.categoryId, 'food');
    },
  );

  testWidgets(
    'suggests, but does not auto-select, the last category for a seller',
    (tester) async {
      final repository = _RecordingInvoiceRepository()
        ..merchantCategories['Quán Mới'] = 'food';
      await tester.pumpWidget(app(ocrInvoice(), repository));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('category-suggestion-chip')), findsNothing);

      final seller = find.widgetWithText(TextFormField, 'Tên người bán *');
      await tester.enterText(seller, 'Quán Mới');
      // Rời ô tên bằng cách chuyển focus sang ô địa chỉ.
      await tester.tap(find.byKey(const Key('seller-address-field')));
      await tester.pumpAndSettle();

      final chip = find.byKey(const Key('category-suggestion-chip'));
      expect(chip, findsOneWidget);
      expect(find.text('Lần trước: Ăn uống'), findsOneWidget);
      // Chưa tự chọn: danh mục hiện tại vẫn là Khác.
      expect(find.text('Khác'), findsOneWidget);

      await tester.ensureVisible(chip);
    await tester.tap(chip);
      await tester.pumpAndSettle();
      expect(chip, findsNothing);

      await tester.ensureVisible(
        find.byKey(const Key('confirm-invoice-button')),
      );
      await tester.tap(find.byKey(const Key('confirm-invoice-button')));
      await tester.pumpAndSettle();
      expect(repository.savedInvoice?.categoryId, 'food');
    },
  );
}

class _RecordingInvoiceRepository implements InvoiceRepository {
  InvoiceEntity? savedInvoice;
  final merchantCategories = <String, String>{};
  final savedRules = <String, String>{};

  @override
  Future<String?> categoryForMerchant(String merchant) async =>
      merchantCategories[merchant.trim()];

  @override
  Future<void> saveMerchantRule(String merchant, String categoryId) async {
    savedRules[merchant] = categoryId;
  }

  CategoryEntity? savedCategory;
  void Function(CategoryEntity)? onCategorySaved;

  @override
  Future<void> saveCategory(CategoryEntity category) async {
    savedCategory = category;
    onCategorySaved?.call(category);
  }

  @override
  Future<void> saveInvoice(InvoiceEntity invoice) async {
    savedInvoice = invoice;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

Widget _reviewApp(InvoiceEntity invoice, {InvoiceRepository? repository}) =>
    ProviderScope(
      overrides: [
        if (repository != null)
          invoiceRepositoryProvider.overrideWithValue(repository),
        categoriesProvider.overrideWith((ref) => Stream.value(const [])),
      ],
      child: MaterialApp(
        locale: const Locale('vi'),
        supportedLocales: const [Locale('vi'), Locale('en')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        home: ReviewInvoiceScreen(invoice: invoice),
      ),
    );
