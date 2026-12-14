import 'package:flutter/foundation.dart';
import 'package:uuid/uuid.dart';

import '../../../core/constants/app_constants.dart';
import '../../../core/errors/app_exception.dart';
import '../../invoices/domain/invoice_models.dart';
import '../../invoices/domain/invoice_repository.dart';
import '../data/ai_extraction_client.dart';
import '../data/heuristic_text_extractor.dart';
import '../data/local_onnx_ocr_service.dart';
import '../data/pdf_text_service.dart';
import '../data/xml_invoice_extractor.dart';
import '../domain/duplicate_detector.dart';
import '../domain/extraction.dart';
import '../domain/invoice_extractor_registry.dart';
import '../domain/local_receipt_rule_parser.dart';
import '../domain/merchant_category_classifier.dart';
import '../domain/ocr_text_normalizer.dart';

class ImportOutcome {
  const ImportOutcome({
    required this.result,
    this.exactDuplicate,
    this.likelyDuplicate,
    this.sourceImageBytes,
    this.sourceImageFileName,
  });

  final ExtractionResult result;
  final InvoiceEntity? exactDuplicate;
  final DuplicateMatch? likelyDuplicate;
  final Uint8List? sourceImageBytes;
  final String? sourceImageFileName;
}

/// Shown on platforms without the on-device receipt OCR (iOS, web).
const imageImportUnsupportedMessage =
    'Quét hóa đơn từ ảnh chưa được hỗ trợ trên nền tảng này. Hiện chỉ hỗ trợ Android.';

class ImportCoordinator {
  ImportCoordinator({
    required InvoiceRepository repository,
    required XmlInvoiceExtractor xmlExtractor,
    required PdfTextService pdfTextService,
    required AiExtractionClient aiExtractor,
    required HeuristicTextExtractor heuristicExtractor,
    LocalOnnxOcrService? localOcrService,
    DuplicateDetector duplicateDetector = const DuplicateDetector(),
    MerchantCategoryClassifier merchantClassifier =
        const MerchantCategoryClassifier(),
    bool classifyMerchantLocally = false,
    void Function({required bool matched})? onLocalMerchantClassification,
    Uuid uuid = const Uuid(),
    Iterable<InvoiceExtractor> additionalExtractors = const [],
  }) : _repository = repository,
       _merchantClassifier = merchantClassifier,
       _classifyMerchantLocally = classifyMerchantLocally,
       _onLocalMerchantClassification = onLocalMerchantClassification,
       _pdfTextService = pdfTextService,
       _aiExtractor = aiExtractor,
       _heuristicExtractor = heuristicExtractor,
       _localOcrService = localOcrService,
       _localReceiptParser = LocalReceiptRuleParser(),
       _duplicateDetector = duplicateDetector,
       _uuid = uuid,
       _extractorRegistry = InvoiceExtractorRegistry([
         xmlExtractor,
         ...additionalExtractors,
       ]);

  final InvoiceRepository _repository;
  final PdfTextService _pdfTextService;
  final AiExtractionClient _aiExtractor;
  final HeuristicTextExtractor _heuristicExtractor;
  final LocalOnnxOcrService? _localOcrService;
  final LocalReceiptRuleParser _localReceiptParser;
  final DuplicateDetector _duplicateDetector;
  final MerchantCategoryClassifier _merchantClassifier;

  /// H8 (`ai.classify.local`): run `merchant-rules-v1` on device instead of
  /// calling the `classify` action (saves a round trip and a quota unit).
  final bool _classifyMerchantLocally;
  final void Function({required bool matched})? _onLocalMerchantClassification;

  final Uuid _uuid;
  final InvoiceExtractorRegistry _extractorRegistry;

  Future<ImportOutcome> importFile({
    required Uint8List bytes,
    required String fileName,
    String? localPath,
  }) async {
    _validateSize(bytes);
    final lowerName = fileName.toLowerCase();
    if (lowerName.endsWith('.pdf')) {
      PdfTextService.validateSignature(bytes);
      final text = await _pdfTextService.extractText(bytes, fileName: fileName);
      final input = ExtractionInput(
        bytes: bytes,
        fileName: fileName,
        sourceType: InvoiceSourceType.pdfText,
        localPath: localPath,
        ocrText: OcrTextNormalizer.normalize(text),
      );
      return _complete(await _extractText(input));
    }
    final input = ExtractionInput(
      bytes: bytes,
      fileName: fileName,
      sourceType: InvoiceSourceType.xml,
      localPath: localPath,
    );
    return _complete(await _extractorRegistry.extract(input));
  }

  /// Whether receipt images can be read on this device (Android only).
  bool get canImportImage => _localOcrService?.isSupported ?? false;

  /// Image receipts are read only by the on-device OCR: the image never leaves
  /// the phone. Uncertain fields keep a lower evidence confidence so the review
  /// screen asks the user to check them. Completing [cancelSignal] stops the
  /// OCR at once and throws [RequestCancelledException].
  Future<ImportOutcome> importImage({
    required Uint8List bytes,
    required String fileName,
    required String imagePath,
    Future<void>? cancelSignal,
  }) async {
    if (!canImportImage) {
      throw const UnsupportedSourceException(imageImportUnsupportedMessage);
    }
    _validateSize(bytes);
    final input = ExtractionInput(
      bytes: bytes,
      fileName: fileName,
      sourceType: InvoiceSourceType.imageOcr,
      localPath: imagePath,
    );
    final extracted = await _tryExtractImageLocally(input, cancelSignal);
    if (extracted == null) {
      throw const ExtractionException(
        'Không đọc được hóa đơn trên thiết bị. Bạn có thể chụp lại rõ hơn hoặc nhập thủ công.',
      );
    }
    final outcome = await _complete(extracted);
    return ImportOutcome(
      result: outcome.result,
      exactDuplicate: outcome.exactDuplicate,
      likelyDuplicate: outcome.likelyDuplicate,
      sourceImageBytes: bytes,
      sourceImageFileName: fileName,
    );
  }

  InvoiceEntity createManualDraft() {
    final now = DateTime.now();
    return InvoiceEntity(
      id: _uuid.v4(),
      sellerName: '',
      issuedAt: now,
      currencyCode: AppConstants.defaultCurrency,
      subtotalMinor: 0,
      taxMinor: 0,
      totalMinor: 0,
      sourceType: InvoiceSourceType.manual,
      status: InvoiceStatus.needsReview,
      createdAt: now,
      updatedAt: now,
    );
  }

  Future<ImportOutcome> _complete(ExtractionResult result) async {
    final categories = await _repository.watchCategories().first;
    final merchantRuleCategoryId = await _repository.categoryForMerchant(
      result.invoice.sellerName,
    );
    var categoryId = merchantRuleCategoryId ?? result.invoice.categoryId;
    if (merchantRuleCategoryId == null &&
        (categoryId == null || categoryId == 'other') &&
        _classifyMerchantLocally) {
      final merchantCategoryId = _merchantClassifier.classify(
        result.invoice.sellerName,
      );
      _onLocalMerchantClassification?.call(matched: merchantCategoryId != null);
      if (merchantCategoryId != null) categoryId = merchantCategoryId;
    } else if (merchantRuleCategoryId == null &&
        (categoryId == null || categoryId == 'other') &&
        _aiExtractor.isConfigured) {
      try {
        final merchantCategoryId = await _aiExtractor.classifyMerchant(
          result.invoice.sellerName,
        );
        if (merchantCategoryId != null && merchantCategoryId != 'other') {
          categoryId = merchantCategoryId;
        }
      } on NetworkException {
        // Classification is an enrichment step; import must remain offline-first.
      }
    }
    final availableCategoryIds = categories
        .map((category) => category.id)
        .toSet();
    if (categoryId != null && !availableCategoryIds.contains(categoryId)) {
      categoryId = availableCategoryIds.contains('other') ? 'other' : null;
    }
    final resolvedResult = ExtractionResult(
      invoice: result.invoice.copyWith(
        categoryId: categoryId,
        // OCR ảnh không còn trích dòng hàng để hiển thị; danh mục là của cả
        // hóa đơn. XML/PDF có dòng có cấu trúc thì giữ nguyên.
        lines: result.invoice.sourceType == InvoiceSourceType.imageOcr
            ? const []
            : result.invoice.lines,
      ),
      adapterName: result.adapterName,
      adapterVersion: result.adapterVersion,
      warnings: result.warnings,
    );
    final hash = resolvedResult.invoice.sourceHash;
    final exact = hash == null
        ? null
        : await _repository.findBySourceHash(hash);
    final existing = await _repository.findDuplicateCandidates(
      resolvedResult.invoice,
    );
    final fuzzy = exact == null
        ? _duplicateDetector.findLikelyDuplicate(
            resolvedResult.invoice,
            existing,
          )
        : null;
    return ImportOutcome(
      result: resolvedResult,
      exactDuplicate: exact,
      likelyDuplicate: fuzzy,
    );
  }

  Future<ExtractionResult> _extractText(ExtractionInput input) async {
    if (!_aiExtractor.canHandle(input)) {
      return _heuristicExtractor.extract(input);
    }
    try {
      return await _aiExtractor.extract(input);
    } on NetworkException catch (error) {
      final fallback = await _heuristicExtractor.extract(input);
      return ExtractionResult(
        invoice: fallback.invoice,
        adapterName: fallback.adapterName,
        adapterVersion: fallback.adapterVersion,
        warnings: [
          'Dịch vụ AI tạm thời không khả dụng: ${error.message}',
          ...fallback.warnings,
        ],
      );
    }
  }

  /// Reads the receipt with the on-device OCR (seller, address, date, total).
  /// Returns null when the engine is unavailable or found no text.
  Future<ExtractionResult?> _tryExtractImageLocally(
    ExtractionInput input,
    Future<void>? cancelSignal,
  ) async {
    final service = _localOcrService;
    if (service == null || !service.isSupported) return null;
    final ocr = await service.recognizeReceipt(
      input.bytes,
      cancelSignal: cancelSignal,
    );
    if (ocr == null || ocr.lines.isEmpty) return null;
    return _localReceiptParser.parse(ocr: ocr, input: input);
  }

  void _validateSize(Uint8List bytes) {
    if (bytes.length > AppConstants.maxImportBytes) {
      throw const ValidationException('File vượt quá giới hạn 15 MB.');
    }
    if (bytes.isEmpty) {
      throw const ValidationException('File rỗng hoặc không thể đọc.');
    }
  }
}
