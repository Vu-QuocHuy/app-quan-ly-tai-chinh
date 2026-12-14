import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/database/app_database.dart';
import 'package:hoadon_insight/core/errors/app_exception.dart';
import 'package:hoadon_insight/features/ingestion/application/import_coordinator.dart';
import 'package:hoadon_insight/features/ingestion/data/ai_extraction_client.dart';
import 'package:hoadon_insight/features/ingestion/data/heuristic_text_extractor.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/data/pdf_text_service.dart';
import 'package:hoadon_insight/features/ingestion/data/xml_invoice_extractor.dart';
import 'package:hoadon_insight/features/invoices/data/drift_invoice_repository.dart';

void main() {
  late AppDatabase database;
  late DriftInvoiceRepository repository;

  setUp(() {
    database = AppDatabase(NativeDatabase.memory());
    repository = DriftInvoiceRepository(database);
  });

  tearDown(() async {
    await database.close();
  });

  test('runs XML extraction through repository completion', () async {
    final coordinator = _buildCoordinator(repository);
    const xml = '''
<HDon>
  <DLHDon>
    <TTChung><NLap>2026-09-17</NLap></TTChung>
    <NDHDon>
      <NBan><Ten>Công ty TNHH Finmi</Ten></NBan>
      <TToan><TgTTTBSo>125000</TgTTTBSo></TToan>
    </NDHDon>
  </DLHDon>
</HDon>
''';

    final outcome = await coordinator.importFile(
      bytes: Uint8List.fromList(utf8.encode(xml)),
      fileName: 'invoice.xml',
    );

    expect(outcome.result.invoice.sellerName, 'Công ty TNHH Finmi');
    expect(outcome.result.invoice.totalMinor, 125000);
    expect(outcome.exactDuplicate, isNull);
  });

  test('importImage extracts 4 receipt fields offline via on-device OCR', () async {
    final aiExtractor = _FakeAiExtractor();
    final localOcr = _FakeLocalOnnxOcrService(
      const LocalOcrResponse(
        modelName: 'viesvtr_int8_static',
        imageWidth: 800,
        imageHeight: 1200,
        detMs: 30,
        recMs: 100,
        totalMs: 130,
        lines: [
          LocalOcrBoxLine(
            text: 'MINIMART AN AN',
            confidence: 0.99,
            x1: 200,
            y1: 60,
            x2: 500,
            y2: 100,
          ),
          LocalOcrBoxLine(
            text: '12 Đường Trần Phú, Q. Hà Đông',
            confidence: 0.96,
            x1: 120,
            y1: 110,
            x2: 600,
            y2: 145,
          ),
          LocalOcrBoxLine(
            text: 'Ngày: 15/08/2026',
            confidence: 0.98,
            x1: 60,
            y1: 170,
            x2: 320,
            y2: 200,
          ),
          LocalOcrBoxLine(
            text: 'Tổng cộng',
            confidence: 0.98,
            x1: 60,
            y1: 420,
            x2: 220,
            y2: 455,
          ),
          LocalOcrBoxLine(
            text: '75.000',
            confidence: 0.98,
            x1: 600,
            y1: 420,
            x2: 720,
            y2: 455,
          ),
        ],
      ),
    );
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: aiExtractor,
      localOcrService: localOcr,
      classifyMerchantLocally: true,
    );

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([7, 8, 9]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
    );

    expect(outcome.result.adapterName, 'local-onnx-viesvtr');
    expect(outcome.result.invoice.sellerName, 'MINIMART AN AN');
    expect(outcome.result.invoice.totalMinor, 75000);
    expect(outcome.result.invoice.issuedAt, DateTime(2026, 8, 15));
    expect(outcome.result.invoice.lines, isEmpty);
    expect(aiExtractor.classifyCalls, 0);
  });

  test('importImage reports an unsupported platform when local OCR is unavailable', () async {
    for (final coordinator in [
      _buildCoordinator(repository),
      _buildCoordinator(repository, localOcrService: _UnsupportedLocalOnnxOcrService()),
    ]) {
      expect(coordinator.canImportImage, isFalse);
      await expectLater(
        coordinator.importImage(
          bytes: Uint8List.fromList([1, 2, 3]),
          fileName: 'receipt.jpg',
          imagePath: '/tmp/receipt.jpg',
        ),
        throwsA(
          isA<UnsupportedSourceException>().having(
            (e) => e.message,
            'message',
            imageImportUnsupportedMessage,
          ),
        ),
      );
    }
  });

  test('importImage stops at once when the cancel signal completes', () async {
    final coordinator = _buildCoordinator(
      repository,
      localOcrService: _HangingLocalOnnxOcrService(),
    );
    final cancel = Completer<void>();
    final future = coordinator.importImage(
      bytes: Uint8List.fromList([1, 2, 3]),
      fileName: 'receipt.jpg',
      imagePath: '/tmp/receipt.jpg',
      cancelSignal: cancel.future,
    );
    cancel.complete();
    await expectLater(future, throwsA(isA<RequestCancelledException>()));
  });

  test('H8: classifies merchant on device without calling cloud classify', () async {
    final aiExtractor = _FakeAiExtractor(merchantCategoryId: 'shopping');
    final localOcr = _FakeLocalOnnxOcrService(
      const LocalOcrResponse(
        modelName: 'viesvtr_int8_static',
        imageWidth: 800,
        imageHeight: 1200,
        detMs: 20,
        recMs: 80,
        totalMs: 100,
        lines: [
          LocalOcrBoxLine(
            text: 'HIGHLANDS COFFEE',
            confidence: 0.99,
            x1: 200,
            y1: 60,
            x2: 520,
            y2: 100,
          ),
          LocalOcrBoxLine(
            text: 'Tổng cộng',
            confidence: 0.98,
            x1: 60,
            y1: 420,
            x2: 220,
            y2: 455,
          ),
          LocalOcrBoxLine(
            text: '45.000',
            confidence: 0.98,
            x1: 600,
            y1: 420,
            x2: 720,
            y2: 455,
          ),
        ],
      ),
    );
    var localMatched = false;
    final coordinator = _buildCoordinator(
      repository,
      aiExtractor: aiExtractor,
      localOcrService: localOcr,
      classifyMerchantLocally: true,
      onLocalMerchantClassification: ({required bool matched}) {
        localMatched = matched;
      },
    );

    final outcome = await coordinator.importImage(
      bytes: Uint8List.fromList([4, 5, 6]),
      fileName: 'coffee.jpg',
      imagePath: '/tmp/coffee.jpg',
    );

    expect(localMatched, isTrue);
    expect(aiExtractor.classifyCalls, 0);
    expect(outcome.result.invoice.categoryId, isNotNull);
    expect(outcome.result.invoice.categoryId, isNot('other'));
  });
}

ImportCoordinator _buildCoordinator(
  DriftInvoiceRepository repository, {
  AiExtractionClient? aiExtractor,
  LocalOnnxOcrService? localOcrService,
  bool classifyMerchantLocally = false,
  void Function({required bool matched})? onLocalMerchantClassification,
}) {
  return ImportCoordinator(
    repository: repository,
    xmlExtractor: XmlInvoiceExtractor(),
    pdfTextService: const PdfTextService(),
    aiExtractor: aiExtractor ?? AiExtractionClient(enabled: false),
    heuristicExtractor: HeuristicTextExtractor(),
    localOcrService: localOcrService,
    classifyMerchantLocally: classifyMerchantLocally,
    onLocalMerchantClassification: onLocalMerchantClassification,
  );
}

class _FakeAiExtractor extends AiExtractionClient {
  _FakeAiExtractor({this.merchantCategoryId}) : super(enabled: false);

  final String? merchantCategoryId;
  int classifyCalls = 0;

  @override
  bool get isConfigured => true;

  @override
  Future<String?> classifyMerchant(String merchant) async {
    classifyCalls++;
    return merchantCategoryId;
  }
}

class _FakeLocalOnnxOcrService extends LocalOnnxOcrService {
  _FakeLocalOnnxOcrService(this._response);

  final LocalOcrResponse _response;

  @override
  bool get isSupported => true;

  @override
  Future<LocalOcrResponse?> recognizeReceipt(
    Uint8List imageBytes, {
    Future<void>? cancelSignal,
  }) async {
    return _response;
  }
}

/// Never finishes on its own: only the cancel signal can end the call.
class _HangingLocalOnnxOcrService extends LocalOnnxOcrService {
  @override
  bool get isSupported => true;

  @override
  Future<LocalOcrResponse?> recognizeReceipt(
    Uint8List imageBytes, {
    Future<void>? cancelSignal,
  }) async {
    await cancelSignal;
    throw const RequestCancelledException();
  }
}

class _UnsupportedLocalOnnxOcrService extends LocalOnnxOcrService {
  @override
  bool get isSupported => false;
}
