import 'dart:io';
import 'dart:typed_data';

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/database/app_database.dart';
import 'package:hoadon_insight/core/errors/app_exception.dart';
import 'package:hoadon_insight/core/monitoring/ai_lab_store.dart';
import 'package:hoadon_insight/features/ingestion/application/import_coordinator.dart';
import 'package:hoadon_insight/features/ingestion/data/ai_extraction_client.dart';
import 'package:hoadon_insight/features/ingestion/data/heuristic_text_extractor.dart';
import 'package:hoadon_insight/features/ingestion/data/pdf_text_service.dart';
import 'package:hoadon_insight/features/ingestion/data/xml_invoice_extractor.dart';
import 'package:hoadon_insight/features/ingestion/domain/extraction.dart';
import 'package:hoadon_insight/features/ingestion/domain/source_hasher.dart';
import 'package:hoadon_insight/features/invoices/data/drift_invoice_repository.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';

void main() {
  late AppDatabase database;
  late DriftInvoiceRepository repository;

  setUp(() {
    database = AppDatabase(NativeDatabase.memory());
    repository = DriftInvoiceRepository(database);
  });

  tearDown(() {
    AiLabStore.instance.tamperExtractTotal = false;
    return database.close();
  });

  test('runs XML extraction through repository completion', () async {
    final coordinator = _buildCoordinator(repository);
    final bytes = await File('test/fixtures/xml/vn_einvoice.xml').readAsBytes();
    await repository.saveMerchantRule('CÔNG TY TNHH DEMO', 'education');

    final outcome = await coordinator.importFile(
      bytes: bytes,
      fileName: 'invoice.xml',
    );

    expect(outcome.result.invoice.sellerName, 'CÔNG TY TNHH DEMO');
    expect(outcome.result.invoice.totalMinor, 110000);
    expect(outcome.result.invoice.lines, hasLength(1));
    expect(outcome.result.invoice.categoryId, 'education');
    expect(outcome.exactDuplicate, isNull);
    expect(outcome.likelyDuplicate, isNull);
  });

  test('sends the original image to the configured VLM extractor', () async {
    final aiExtractor = _FakeAiExtractor();
    final coordinator = _buildCoordinator(repository, aiExtractor: aiExtractor);
    final bytes = Uint8List.fromList([1, 2, 3]);

    final outcome = await coordinator.importImage(
      bytes: bytes,
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(aiExtractor.imageExtractionCalls, 1);
    expect(aiExtractor.lastImageBytes, bytes);
    expect(outcome.result.invoice.sourceType, InvoiceSourceType.imageOcr);
    expect(outcome.result.adapterName, 'fake-vlm-image');
  });

  test(
    'O4 ON: opens five saved images without calling the VLM again',
    () async {
      final now = DateTime(2026, 9, 17);
      final aiExtractor = _FakeAiExtractor();
      final coordinator = _buildCoordinator(
        repository,
        aiExtractor: aiExtractor,
        precheckDedup: true,
      );
      for (var index = 0; index < 5; index++) {
        final bytes = Uint8List.fromList([1, 2, index]);
        await repository.saveInvoice(
          InvoiceEntity(
            id: 'existing-$index',
            sellerName: 'Siêu thị Demo',
            currencyCode: 'VND',
            subtotalMinor: 125000,
            taxMinor: 0,
            totalMinor: 125000,
            sourceType: InvoiceSourceType.imageOcr,
            sourceHash: SourceHasher.sha256Of(bytes),
            status: InvoiceStatus.confirmed,
            createdAt: now,
            updatedAt: now,
          ),
        );
        final outcome = await coordinator.importImage(
          bytes: bytes,
          fileName: 'receipt.jpg',
          imagePath: '/tmp/receipt.jpg',
        );
        expect(outcome.exactDuplicate?.id, 'existing-$index');
        expect(outcome.result.invoice.id, 'existing-$index');
      }
      expect(aiExtractor.imageExtractionCalls, 0);
    },
  );

  test('O4 OFF (B0): a saved image still reaches the VLM', () async {
    final now = DateTime(2026, 9, 17);
    final bytes = Uint8List.fromList([1, 2, 77]);
    await repository.saveInvoice(
      InvoiceEntity(
        id: 'existing-b0',
        sellerName: 'Siêu thị Demo',
        currencyCode: 'VND',
        subtotalMinor: 125000,
        taxMinor: 0,
        totalMinor: 125000,
        sourceType: InvoiceSourceType.imageOcr,
        sourceHash: SourceHasher.sha256Of(bytes),
        status: InvoiceStatus.confirmed,
        createdAt: now,
        updatedAt: now,
      ),
    );
    final aiExtractor = _FakeAiExtractor();
    final coordinator = _buildCoordinator(repository, aiExtractor: aiExtractor);

    await coordinator.importImage(
      bytes: bytes,
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(aiExtractor.imageExtractionCalls, 1);
  });

  test('O4 ON: reports the bytes of a blocked duplicate', () async {
    final now = DateTime(2026, 9, 17);
    final bytes = Uint8List.fromList([1, 2, 3, 4, 5]);
    await repository.saveInvoice(
      InvoiceEntity(
        id: 'existing-cb',
        sellerName: 'Siêu thị Demo',
        currencyCode: 'VND',
        subtotalMinor: 125000,
        taxMinor: 0,
        totalMinor: 125000,
        sourceType: InvoiceSourceType.imageOcr,
        sourceHash: SourceHasher.sha256Of(bytes),
        status: InvoiceStatus.confirmed,
        createdAt: now,
        updatedAt: now,
      ),
    );
    final blocked = <int>[];
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: _FakeAiExtractor(),
      precheckDedup: true,
      onDuplicateBlocked: blocked.add,
    );

    await coordinator.importImage(
      bytes: bytes,
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(blocked, [5]);
  });

  test('O5 OFF (B0): a mismatching total keeps the model confidence', () async {
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: _FakeAiExtractor(mismatchedTotal: true),
    );

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([9, 9, 1]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(_totalConfidence(outcome), 0.75);
  });

  test('O5 ON: a mismatching total drops confidence to 0.50', () async {
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: _FakeAiExtractor(mismatchedTotal: true),
      validatorEnabled: true,
    );

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([9, 9, 2]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(_totalConfidence(outcome), 0.5);
  });

  test(
    'AI Lab tamper ON + validator ON: total is raised and confidence 0.50',
    () async {
      AiLabStore.instance.tamperExtractTotal = true;
      final coordinator = _buildCoordinator(
        repository,
        aiExtractor: _FakeAiExtractor(withEvidence: true),
        validatorEnabled: true,
      );

      final outcome = await coordinator.importImage(
        bytes: Uint8List.fromList([9, 9, 3]),
        fileName: 'receipt.jpg',
        imagePath: '/tmp/receipt.jpg',
      );

      expect(outcome.result.invoice.totalMinor, 137500);
      expect(_totalConfidence(outcome), 0.5);
    },
  );

  test(
    'AI Lab tamper ON + validator OFF (B0): confidence is unchanged',
    () async {
      AiLabStore.instance.tamperExtractTotal = true;
      final coordinator = _buildCoordinator(
        repository,
        aiExtractor: _FakeAiExtractor(withEvidence: true),
      );

      final outcome = await coordinator.importImage(
        bytes: Uint8List.fromList([9, 9, 4]),
        fileName: 'receipt.jpg',
        imagePath: '/tmp/receipt.jpg',
      );

      expect(outcome.result.invoice.totalMinor, 137500);
      expect(_totalConfidence(outcome), 0.75);
    },
  );

  test('AI Lab tamper OFF: the extracted total is untouched', () async {
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: _FakeAiExtractor(withEvidence: true),
      validatorEnabled: true,
    );

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([9, 9, 5]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(outcome.result.invoice.totalMinor, 125000);
    expect(_totalConfidence(outcome), 0.75);
  });

  test('O5 ON: a consistent total keeps confidence 0.75', () async {
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: _FakeAiExtractor(withEvidence: true),
      validatorEnabled: true,
    );

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([9, 9, 3]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(_totalConfidence(outcome), 0.75);
  });

  test('requires the VLM service for image extraction', () async {
    final coordinator = _buildCoordinator(repository);

    await expectLater(
      coordinator.importImage(
        bytes: Uint8List.fromList([1, 2, 3]),
        fileName: 'receipt.jpg',
        imagePath: '/tmp/receipt.jpg',
      ),
      throwsA(isA<NetworkException>()),
    );
  });

  test('O4 ON: passes the same pending import ID on each attempt', () async {
    final aiExtractor = _FakeAiExtractor();
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: aiExtractor,
      precheckDedup: true,
    );
    for (var attempt = 0; attempt < 2; attempt++) {
      await coordinator.importImage(
        bytes: Uint8List.fromList([1, 2, 3]),
        fileName: 'receipt.jpg',
        imagePath: '/tmp/receipt.jpg',
        requestId: 'pending-import-1',
      );
    }

    expect(aiExtractor.imageRequestIds, [
      'pending-import-1',
      'pending-import-1',
    ]);
  });

  test('O4 OFF (B0): leaves the request ID to the client, like main', () async {
    final aiExtractor = _FakeAiExtractor();
    final coordinator = _buildCoordinator(repository, aiExtractor: aiExtractor);
    await coordinator.importImage(
      bytes: Uint8List.fromList([1, 2, 3]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
      requestId: 'pending-import-1',
    );

    // A null ID makes AiExtractionClient create a new one per call, so the
    // server never replays a stored result in B0.
    expect(aiExtractor.imageRequestIds, [null]);
  });

  test(
    'keeps the category returned by extraction when no merchant rule exists',
    () async {
      final coordinator = _buildCoordinator(
        repository,
        aiExtractor: _FakeAiExtractor(),
      );

      final outcome = await coordinator.importImage(
        bytes: Uint8List.fromList([7, 8, 9]),
        fileName: 'receipt.jpg',
        imagePath: '/tmp/receipt.jpg',
      );

      expect(outcome.result.invoice.categoryId, 'food');
    },
  );

  test('uses a shared item category when invoice category is other', () async {
    final aiExtractor = _FakeAiExtractor(
      extractedCategoryId: 'other',
      lineCategoryIds: const ['food'],
      merchantCategoryId: 'other',
    );
    final coordinator = _buildCoordinator(repository, aiExtractor: aiExtractor);

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([7, 8, 9]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(outcome.result.invoice.categoryId, 'food');
    expect(outcome.result.invoice.lines.single.categoryId, 'food');
  });

  test(
    'H8: classifies the merchant on device without calling classify',
    () async {
      final aiExtractor = _FakeAiExtractor(
        extractedCategoryId: 'other',
        merchantCategoryId: 'shopping',
        sellerName: 'Highlands Coffee Quận 1',
      );
      final matches = <bool>[];
      final coordinator = _buildCoordinator(
        repository,
        aiExtractor: aiExtractor,
        classifyMerchantLocally: true,
        onLocalMerchantClassification: ({required matched}) =>
            matches.add(matched),
      );

      final outcome = await coordinator.importImage(
        bytes: Uint8List.fromList([4, 5, 6]),
        fileName: 'receipt.jpg',
        imagePath: '/tmp/receipt.jpg',
      );

      expect(outcome.result.invoice.categoryId, 'food');
      expect(aiExtractor.classifyCalls, 0);
      expect(matches, [true]);
    },
  );

  test('B0: still calls classify when local classification is off', () async {
    final aiExtractor = _FakeAiExtractor(
      extractedCategoryId: 'other',
      merchantCategoryId: 'shopping',
      sellerName: 'Highlands Coffee Quận 1',
    );
    final coordinator = _buildCoordinator(repository, aiExtractor: aiExtractor);

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([4, 5, 7]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(outcome.result.invoice.categoryId, 'shopping');
    expect(aiExtractor.classifyCalls, 1);
  });

  // 'Quà tặng' contains 'qua', which main's substring rules file under food.
  for (final (flagOn, expected) in [(false, 'food'), (true, null)]) {
    test(
      'line rules with classify.local ${flagOn ? 'ON' : 'OFF (B0)'}',
      () async {
        final coordinator = _buildCoordinator(
          repository,
          aiExtractor: _FakeAiExtractor(
            extractedCategoryId: 'shopping',
            lineDescriptions: const ['Quà tặng sinh nhật'],
          ),
          classifyMerchantLocally: flagOn,
        );

        final outcome = await coordinator.importImage(
          bytes: Uint8List.fromList([4, 5, 8]),
          fileName: 'receipt.jpg',
          imagePath: '/tmp/receipt.jpg',
        );

        expect(outcome.result.invoice.lines.single.categoryId, expected);
      },
    );
  }
}

ImportCoordinator _buildCoordinator(
  DriftInvoiceRepository repository, {
  AiExtractionClient? aiExtractor,
  bool classifyMerchantLocally = false,
  void Function({required bool matched})? onLocalMerchantClassification,
  bool precheckDedup = false,
  bool validatorEnabled = false,
  void Function(int payloadBytes)? onDuplicateBlocked,
}) {
  return ImportCoordinator(
    repository: repository,
    xmlExtractor: XmlInvoiceExtractor(),
    pdfTextService: const PdfTextService(),
    aiExtractor: aiExtractor ?? AiExtractionClient(enabled: false),
    heuristicExtractor: HeuristicTextExtractor(),
    classifyMerchantLocally: classifyMerchantLocally,
    onLocalMerchantClassification: onLocalMerchantClassification,
    precheckDedup: precheckDedup,
    validatorEnabled: validatorEnabled,
    onDuplicateBlocked: onDuplicateBlocked,
  );
}

double _totalConfidence(ImportOutcome outcome) => outcome
    .result
    .invoice
    .evidence
    .firstWhere((item) => item.fieldName == 'totalMinor')
    .confidence;

class _FakeAiExtractor extends AiExtractionClient {
  _FakeAiExtractor({
    this.extractedCategoryId = 'food',
    this.lineCategoryIds = const [],
    this.lineDescriptions = const [],
    this.merchantCategoryId,
    this.sellerName = 'Siêu thị Demo',
    this.mismatchedTotal = false,
    this.withEvidence = false,
  }) : super(enabled: false);

  /// Subtotal 125.000 but total 150.000: the arithmetic does not reconcile.
  final bool mismatchedTotal;
  final bool withEvidence;

  final String extractedCategoryId;
  final String sellerName;
  int classifyCalls = 0;
  final List<String> lineCategoryIds;

  /// Lines without a category, so the on-device line rules decide.
  final List<String> lineDescriptions;
  final String? merchantCategoryId;

  int imageExtractionCalls = 0;
  final imageRequestIds = <String?>[];
  Uint8List? lastImageBytes;

  @override
  bool get isConfigured => true;

  @override
  bool canHandle(ExtractionInput input) => true;

  @override
  Future<ExtractionResult> extract(ExtractionInput input) async {
    return _result(input, adapterName: 'fake-ai-text');
  }

  @override
  Future<ExtractionResult> extractImage(ExtractionInput input) async {
    imageExtractionCalls++;
    imageRequestIds.add(input.requestId);
    lastImageBytes = Uint8List.fromList(input.bytes);
    return _result(input, adapterName: 'fake-vlm-image');
  }

  ExtractionResult _result(
    ExtractionInput input, {
    required String adapterName,
  }) {
    final now = DateTime(2026, 9, 17);
    return ExtractionResult(
      adapterName: adapterName,
      adapterVersion: 'test',
      invoice: InvoiceEntity(
        id: 'ai-invoice',
        sellerName: sellerName,
        currencyCode: 'VND',
        subtotalMinor: 125000,
        taxMinor: 0,
        totalMinor: mismatchedTotal ? 150000 : 125000,
        sourceType: input.sourceType,
        categoryId: extractedCategoryId,
        evidence: mismatchedTotal || withEvidence
            ? [
                FieldEvidenceEntity(
                  id: 'evidence-total',
                  fieldName: 'totalMinor',
                  rawValue: '125000',
                  normalizedValue: '125000',
                  source: input.sourceType,
                  confidence: 0.75,
                ),
              ]
            : const [],
        status: InvoiceStatus.needsReview,
        createdAt: now,
        updatedAt: now,
        lines: [
          for (var index = 0; index < lineCategoryIds.length; index++)
            InvoiceLineEntity(
              id: 'line-$index',
              description: 'Mặt hàng $index',
              totalMinor: 1000,
              categoryId: lineCategoryIds[index],
            ),
          for (var index = 0; index < lineDescriptions.length; index++)
            InvoiceLineEntity(
              id: 'described-line-$index',
              description: lineDescriptions[index],
              totalMinor: 1000,
            ),
        ],
      ),
    );
  }

  @override
  Future<String?> classifyMerchant(String merchant) async {
    classifyCalls++;
    return merchantCategoryId;
  }
}
