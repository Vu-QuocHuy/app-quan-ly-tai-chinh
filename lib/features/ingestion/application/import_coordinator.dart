import 'package:flutter/foundation.dart';
import 'package:uuid/uuid.dart';

import '../../../core/constants/app_constants.dart';
import '../../../core/errors/app_exception.dart';
import '../../../core/monitoring/ai_lab_store.dart';
import '../../ai_lab/application/ai_lab_tamper.dart';
import '../../invoices/domain/invoice_models.dart';
import '../../invoices/domain/invoice_repository.dart';
import '../data/ai_extraction_client.dart';
import '../data/heuristic_text_extractor.dart';
import '../data/pdf_text_service.dart';
import '../data/xml_invoice_extractor.dart';
import '../domain/duplicate_detector.dart';
import '../domain/extraction.dart';
import '../domain/invoice_extractor_registry.dart';
import '../domain/invoice_validator.dart';
import '../domain/line_category_classifier.dart';
import '../domain/merchant_category_classifier.dart';
import '../domain/ocr_text_normalizer.dart';
import '../domain/source_hasher.dart';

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

class ImportCoordinator {
  ImportCoordinator({
    required InvoiceRepository repository,
    required XmlInvoiceExtractor xmlExtractor,
    required PdfTextService pdfTextService,
    required AiExtractionClient aiExtractor,
    required HeuristicTextExtractor heuristicExtractor,
    DuplicateDetector duplicateDetector = const DuplicateDetector(),
    LineCategoryClassifier? lineCategoryClassifier,
    MerchantCategoryClassifier merchantClassifier =
        const MerchantCategoryClassifier(),
    bool classifyMerchantLocally = false,
    void Function({required bool matched})? onLocalMerchantClassification,
    bool precheckDedup = false,
    bool validatorEnabled = false,
    void Function(int payloadBytes)? onDuplicateBlocked,
    Uuid uuid = const Uuid(),
    Iterable<InvoiceExtractor> additionalExtractors = const [],
  }) : _repository = repository,
       _merchantClassifier = merchantClassifier,
       _classifyMerchantLocally = classifyMerchantLocally,
       _onLocalMerchantClassification = onLocalMerchantClassification,
       _precheckDedup = precheckDedup,
       _validatorEnabled = validatorEnabled,
       _onDuplicateBlocked = onDuplicateBlocked,
       _pdfTextService = pdfTextService,
       _aiExtractor = aiExtractor,
       _heuristicExtractor = heuristicExtractor,
       _duplicateDetector = duplicateDetector,
       _lineCategoryClassifier =
           lineCategoryClassifier ??
           LineCategoryClassifier(wholeWordRules: classifyMerchantLocally),
       _uuid = uuid,
       _extractorRegistry = InvoiceExtractorRegistry([
         xmlExtractor,
         ...additionalExtractors,
       ]);

  final InvoiceRepository _repository;
  final PdfTextService _pdfTextService;
  final AiExtractionClient _aiExtractor;
  final HeuristicTextExtractor _heuristicExtractor;
  final DuplicateDetector _duplicateDetector;
  final LineCategoryClassifier _lineCategoryClassifier;
  final MerchantCategoryClassifier _merchantClassifier;

  /// H8 (`ai.classify.local`): run `merchant-rules-v1` on device instead of
  /// calling the `classify` action (saves a round trip and a quota unit).
  final bool _classifyMerchantLocally;
  final void Function({required bool matched})? _onLocalMerchantClassification;

  /// O4 (`ai.extract.precheck_dedup`): look the image hash up before calling
  /// the VLM. Off (B0) the duplicate is only found after extraction.
  final bool _precheckDedup;

  /// O5 (`ai.extract.validator`): replace the model's fixed confidence with
  /// arithmetic evidence (`InvoiceValidator.applyRuleConfidence`).
  final bool _validatorEnabled;

  /// Called with the image size when O4 avoided a model call.
  final void Function(int payloadBytes)? _onDuplicateBlocked;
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

  Future<ImportOutcome> importImage({
    required Uint8List bytes,
    required String fileName,
    required String imagePath,
    Future<void>? abortSignal,
    String? requestId,
  }) async {
    _validateSize(bytes);
    final duplicate = _precheckDedup
        ? await _repository.findBySourceHash(SourceHasher.sha256Of(bytes))
        : null;
    if (duplicate != null) {
      _onDuplicateBlocked?.call(bytes.length);
      return ImportOutcome(
        result: ExtractionResult(
          invoice: duplicate,
          adapterName: 'existing-invoice',
          adapterVersion: 'v1',
        ),
        exactDuplicate: duplicate,
      );
    }
    final input = ExtractionInput(
      bytes: bytes,
      fileName: fileName,
      sourceType: InvoiceSourceType.imageOcr,
      localPath: imagePath,
      abortSignal: abortSignal,
      // O4 also covers retries: a stable ID lets the server replay a stored
      // result. Off (B0) every attempt gets a new ID, like `main`.
      requestId: _precheckDedup ? requestId : null,
    );
    if (!_aiExtractor.isConfigured) {
      throw const NetworkException(
        'Cần kết nối dịch vụ AI để phân tích ảnh hóa đơn. Bạn có thể nhập thủ công.',
      );
    }
    final extracted = await _aiExtractor.extractImage(input);
    // AI Lab scene 6 (debug only): simulate an OCR error on the total before
    // the validator runs, so B1 flags it and B0 does not.
    final invoice = kDebugMode && AiLabStore.instance.tamperExtractTotal
        ? tamperInvoiceTotal(extracted.invoice)
        : extracted.invoice;
    final outcome = await _complete(
      ExtractionResult(
        invoice: _validatorEnabled
            ? const InvoiceValidator().applyRuleConfidence(invoice)
            : invoice,
        adapterName: extracted.adapterName,
        adapterVersion: extracted.adapterVersion,
        warnings: extracted.warnings,
      ),
    );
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
    final classifiedLines = _lineCategoryClassifier.classify(
      result.invoice.lines,
      categories,
    );
    final merchantRuleCategoryId = await _repository.categoryForMerchant(
      result.invoice.sellerName,
    );
    var categoryId = merchantRuleCategoryId ?? result.invoice.categoryId;
    if (merchantRuleCategoryId == null &&
        (categoryId == null || categoryId == 'other') &&
        classifiedLines.isNotEmpty) {
      final lineCategoryIds = classifiedLines
          .map((line) => line.categoryId)
          .toSet();
      if (lineCategoryIds.length == 1 &&
          !lineCategoryIds.contains(null) &&
          !lineCategoryIds.contains('other')) {
        categoryId = lineCategoryIds.single;
      }
    }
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
        lines: classifiedLines,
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

  void _validateSize(Uint8List bytes) {
    if (bytes.length > AppConstants.maxImportBytes) {
      throw const ValidationException('File vượt quá giới hạn 15 MB.');
    }
    if (bytes.isEmpty) {
      throw const ValidationException('File rỗng hoặc không thể đọc.');
    }
  }
}
