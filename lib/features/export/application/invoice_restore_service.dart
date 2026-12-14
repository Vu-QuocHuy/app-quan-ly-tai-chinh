import 'dart:convert';
import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:crypto/crypto.dart';

import '../../../core/constants/app_constants.dart';
import '../../income/data/income_repository.dart';
import '../../invoices/domain/invoice_models.dart';
import '../../invoices/domain/invoice_repository.dart';
import '../../planning/data/plan_repository.dart';
import '../../planning/domain/plan_models.dart';
import 'encrypted_backup_service.dart';

class InvoiceRestorePreview {
  const InvoiceRestorePreview({
    required this.fileName,
    required this.totalCount,
    required this.duplicateCount,
    required this.invalidCount,
    required this.invoices,
    this.incomes = const [],
    this.plans = const [],
    required this.issues,
  });

  final String fileName;
  final int totalCount;
  final int duplicateCount;
  final int invalidCount;
  final List<InvoiceEntity> invoices;
  final List<IncomeEntry> incomes;
  final List<PlanItem> plans;
  final List<String> issues;

  int get readyCount => invoices.length + incomes.length + plans.length;
  bool get canRestore => readyCount > 0;
}

class InvoiceRestoreService {
  const InvoiceRestoreService();

  Future<InvoiceRestorePreview?> pickAndPreview({
    required InvoiceRepository repository,
    IncomeRepository? incomeRepository,
    PlanRepository? planRepository,
    required Iterable<String> categoryIds,
    Future<String?> Function()? requestPassword,
  }) async {
    final files = await FilePicker.pickFiles(
      type: FileType.custom,
      allowedExtensions: const ['json', 'hdbak'],
    );
    if (files.isEmpty) return null;
    final file = files.single;
    if (await file.length() > AppConstants.maxImportBytes) {
      throw const FormatException('Tệp backup vượt quá giới hạn 15 MB.');
    }
    final existing = await repository.watchInvoiceSummaries().first;
    return previewBytes(
      bytes: await file.readAsBytes(),
      fileName: file.name,
      existingIds: existing.map((invoice) => invoice.id).toSet(),
      existingSourceHashes: existing
          .map((invoice) => invoice.sourceHash)
          .whereType<String>()
          .toSet(),
      categoryIds: categoryIds.toSet(),
      existingIncomeIds:
          (await incomeRepository?.getAll() ?? const <IncomeEntry>[])
              .map((entry) => entry.id)
              .toSet(),
      existingPlanIds: (await planRepository?.getAll() ?? const <PlanItem>[])
          .map((item) => item.id)
          .toSet(),
      requestPassword: requestPassword,
    );
  }

  Future<InvoiceRestorePreview?> previewBytes({
    required Uint8List bytes,
    required String fileName,
    Set<String> existingIds = const {},
    Set<String> existingSourceHashes = const {},
    Set<String> categoryIds = const {},
    Set<String> existingIncomeIds = const {},
    Set<String> existingPlanIds = const {},
    Future<String?> Function()? requestPassword,
  }) async {
    if (bytes.isEmpty) {
      throw const FormatException('Không thể đọc nội dung tệp backup.');
    }
    if (bytes.length > AppConstants.maxImportBytes) {
      throw const FormatException('Tệp backup vượt quá giới hạn 15 MB.');
    }
    String content;
    try {
      content = utf8.decode(bytes);
    } on FormatException {
      throw const FormatException('Backup không phải tệp UTF-8 hợp lệ.');
    }
    if (EncryptedBackupService.isEncrypted(content)) {
      final password = await requestPassword?.call();
      if (password == null) return null;
      content = await const EncryptedBackupService().decrypt(content, password);
    }
    return InvoiceRestoreParser.parse(
      content,
      fileName: fileName,
      existingIds: existingIds,
      existingSourceHashes: existingSourceHashes,
      categoryIds: categoryIds,
      existingIncomeIds: existingIncomeIds,
      existingPlanIds: existingPlanIds,
    );
  }

  Future<void> restore(
    InvoiceRestorePreview preview,
    InvoiceRepository repository, {
    IncomeRepository? incomeRepository,
    PlanRepository? planRepository,
  }) async {
    if (!preview.canRestore) return;
    if (preview.incomes.isNotEmpty && incomeRepository == null) {
      throw StateError('Chưa cấu hình kho khoản thu để khôi phục.');
    }
    if (preview.plans.isNotEmpty && planRepository == null) {
      throw StateError('Chưa cấu hình kho kế hoạch để khôi phục.');
    }
    await repository.saveInvoices(preview.invoices);
    if (incomeRepository != null) {
      for (final entry in preview.incomes) {
        await incomeRepository.save(
          entry.amountMinor,
          source: entry.source,
          existing: entry,
        );
      }
    }
    if (planRepository != null) {
      for (final item in preview.plans) {
        await planRepository.save(item);
      }
    }
  }
}

abstract final class InvoiceRestoreParser {
  static const _maxSafeInteger = 9007199254740991;
  static const _maxContentCharacters = AppConstants.maxImportBytes;
  static const _maxInvoices = 5000;
  static const _maxLinesPerInvoice = 200;
  static const _maxEvidencePerInvoice = 200;
  static const _maxTagsPerInvoice = 50;

  static InvoiceRestorePreview parse(
    String content, {
    required String fileName,
    Set<String> existingIds = const {},
    Set<String> existingSourceHashes = const {},
    Set<String> categoryIds = const {},
    Set<String> existingIncomeIds = const {},
    Set<String> existingPlanIds = const {},
  }) {
    if (content.length > _maxContentCharacters) {
      throw const FormatException('Tệp backup vượt quá giới hạn 15 MB.');
    }
    final decoded = jsonDecode(content);
    if (decoded is! Map<String, Object?>) {
      throw const FormatException('Tệp JSON phải có cấu trúc object.');
    }
    if (decoded['format'] != 'hoadon-insight.invoice-export') {
      throw const FormatException('Không đúng định dạng bản sao lưu hóa đơn.');
    }
    if (decoded['version'] != 1) {
      throw FormatException(
        'Phiên bản bản sao lưu không được hỗ trợ: ${decoded['version']}.',
      );
    }
    _verifyChecksum(decoded);
    final rawInvoices = decoded['invoices'];
    final rawIncomes = decoded['incomes'] ?? const [];
    final rawPlans = decoded['plans'] ?? const [];
    if (rawInvoices is! List) {
      throw const FormatException('Bản sao lưu không có danh sách hóa đơn.');
    }
    if (rawInvoices.length > _maxInvoices) {
      throw const FormatException(
        'Bản sao lưu vượt quá 5.000 hóa đơn cho mỗi lần khôi phục.',
      );
    }
    if (rawIncomes is! List || rawIncomes.length > 5000) {
      throw const FormatException(
        'Danh sách khoản thu trong backup không hợp lệ.',
      );
    }
    if (rawPlans is! List || rawPlans.length > 5000) {
      throw const FormatException(
        'Danh sách kế hoạch trong backup không hợp lệ.',
      );
    }

    final knownIds = {...existingIds};
    final knownHashes = {...existingSourceHashes};
    final knownLineIds = <String>{};
    final knownEvidenceIds = <String>{};
    final invoices = <InvoiceEntity>[];
    final issues = <String>[];
    var duplicates = 0;
    var invalid = 0;

    final incomes = <IncomeEntry>[];
    final plans = <PlanItem>[];
    final knownPlanIds = {...existingPlanIds};
    for (var index = 0; index < rawPlans.length; index++) {
      try {
        final raw = rawPlans[index];
        if (raw is! Map) {
          throw const FormatException('Kế hoạch không phải object.');
        }
        var item = PlanItem.fromPayload(Map<String, dynamic>.from(raw));
        if (categoryIds.isNotEmpty) {
          if (item is RecurringBill &&
              item.categoryId != null &&
              !categoryIds.contains(item.categoryId)) {
            item = item.copyWith(clearCategory: true);
          } else if (item is RecurringIncome &&
              !categoryIds.contains(item.categoryId)) {
            item = item.copyWith(
              categoryId: IncomeEntry.unclassifiedCategoryId,
            );
          }
        }
        if (!knownPlanIds.add(item.id)) {
          duplicates++;
          continue;
        }
        plans.add(item);
      } on Object catch (error) {
        invalid++;
        if (issues.length < 20) {
          issues.add('Kế hoạch ${index + 1}: ${_message(error)}');
        }
      }
    }
    final knownIncomeIds = {...existingIncomeIds};
    for (var index = 0; index < rawIncomes.length; index++) {
      try {
        final raw = rawIncomes[index];
        if (raw is! Map) {
          throw const FormatException('Khoản thu không phải object.');
        }
        final parsedEntry = IncomeEntry.fromPayload(
          Map<String, dynamic>.from(raw),
        );
        final entry =
            categoryIds.isNotEmpty &&
                !categoryIds.contains(parsedEntry.categoryId)
            ? IncomeEntry(
                id: parsedEntry.id,
                amountMinor: parsedEntry.amountMinor,
                source: parsedEntry.source,
                note: parsedEntry.note,
                receivedAt: parsedEntry.receivedAt,
                updatedAt: parsedEntry.updatedAt,
                categoryId: IncomeEntry.unclassifiedCategoryId,
              )
            : parsedEntry;
        if (!knownIncomeIds.add(entry.id)) {
          duplicates++;
          continue;
        }
        incomes.add(entry);
      } on Object catch (error) {
        invalid++;
        if (issues.length < 20) {
          issues.add('Khoản thu ${index + 1}: ${_message(error)}');
        }
      }
    }

    for (var index = 0; index < rawInvoices.length; index++) {
      try {
        final raw = rawInvoices[index];
        if (raw is! Map<String, Object?>) {
          throw const FormatException('Dữ liệu hóa đơn không phải object.');
        }
        final invoice = _invoiceFromMap(raw, categoryIds);
        final sourceHash = invoice.sourceHash;
        if (knownIds.contains(invoice.id) ||
            (sourceHash != null && knownHashes.contains(sourceHash))) {
          duplicates++;
          continue;
        }
        final lineIds = invoice.lines.map((line) => line.id).toSet();
        if (lineIds.length != invoice.lines.length ||
            lineIds.any(knownLineIds.contains)) {
          throw const FormatException('ID dòng hàng bị trùng trong backup.');
        }
        final evidenceIds = invoice.evidence.map((item) => item.id).toSet();
        if (evidenceIds.length != invoice.evidence.length ||
            evidenceIds.any(knownEvidenceIds.contains)) {
          throw const FormatException(
            'ID bằng chứng dữ liệu bị trùng trong backup.',
          );
        }
        knownIds.add(invoice.id);
        if (sourceHash != null) knownHashes.add(sourceHash);
        knownLineIds.addAll(lineIds);
        knownEvidenceIds.addAll(evidenceIds);
        invoices.add(invoice);
      } on Object catch (error) {
        invalid++;
        if (issues.length < 20) {
          issues.add('Mục ${index + 1}: ${_message(error)}');
        }
      }
    }

    return InvoiceRestorePreview(
      fileName: fileName,
      totalCount: rawInvoices.length + rawIncomes.length + rawPlans.length,
      duplicateCount: duplicates,
      invalidCount: invalid,
      invoices: List.unmodifiable(invoices),
      incomes: List.unmodifiable(incomes),
      plans: List.unmodifiable(plans),
      issues: List.unmodifiable(issues),
    );
  }

  static void _verifyChecksum(Map<String, Object?> decoded) {
    final expected = decoded['checksumSha256'];
    if (expected == null) return;
    if (expected is! String || !RegExp(r'^[a-f0-9]{64}$').hasMatch(expected)) {
      throw const FormatException('Checksum bản sao lưu không hợp lệ.');
    }
    final withoutChecksum = Map<String, Object?>.from(decoded)
      ..remove('checksumSha256');
    final actual = sha256
        .convert(utf8.encode(jsonEncode(withoutChecksum)))
        .toString();
    if (actual != expected) {
      throw const FormatException(
        'Checksum không khớp; tệp có thể đã hỏng hoặc bị thay đổi.',
      );
    }
  }

  static InvoiceEntity _invoiceFromMap(
    Map<String, Object?> map,
    Set<String> categoryIds,
  ) {
    final categoryId = _optionalString(map, 'categoryId');
    final now = DateTime.now();
    return InvoiceEntity(
      id: _requiredString(map, 'id'),
      sellerName: _requiredString(map, 'sellerName'),
      invoiceSymbol: _optionalString(map, 'invoiceSymbol'),
      sellerAddress: _optionalString(map, 'sellerAddress'),
      issuedAt: _optionalDate(map, 'issuedAt'),
      currencyCode: _requiredString(map, 'currencyCode'),
      subtotalMinor: _requiredInt(map, 'subtotalMinor'),
      taxMinor: _requiredInt(map, 'taxMinor'),
      discountMinor: map['discountMinor'] == null
          ? 0
          : _requiredInt(map, 'discountMinor'),
      totalMinor: _requiredInt(map, 'totalMinor'),
      sourceType: _invoiceSourceType(_requiredString(map, 'sourceType')),
      sourceHash: _optionalString(map, 'sourceHash'),
      status: _enumValue(
        InvoiceStatus.values,
        _requiredString(map, 'status'),
        'status',
      ),
      categoryId: _mapCategory(categoryId, categoryIds),
      notes: _optionalString(map, 'notes'),
      tags: _stringList(map['tags']),
      createdAt: _requiredDate(map, 'createdAt'),
      updatedAt: now,
      confirmedAt: _optionalDate(map, 'confirmedAt'),
      lines: _lines(map['lines'], categoryIds),
      evidence: _evidence(map['evidence']),
    );
  }

  static List<InvoiceLineEntity> _lines(
    Object? value,
    Set<String> categoryIds,
  ) {
    if (value == null) return const [];
    if (value is! List) throw const FormatException('lines không hợp lệ.');
    if (value.length > _maxLinesPerInvoice) {
      throw const FormatException(
        'Một hóa đơn vượt quá 200 dòng hàng được hỗ trợ.',
      );
    }
    return value
        .map((raw) {
          if (raw is! Map<String, Object?>) {
            throw const FormatException('Một dòng hàng không hợp lệ.');
          }
          return InvoiceLineEntity(
            id: _requiredString(raw, 'id'),
            description: _requiredString(raw, 'description'),
            quantity: _optionalDouble(raw, 'quantity'),
            unitPriceMinor: _optionalInt(raw, 'unitPriceMinor'),
            totalMinor: _requiredInt(raw, 'totalMinor'),
            categoryId: _mapCategory(
              _optionalString(raw, 'categoryId'),
              categoryIds,
            ),
          );
        })
        .toList(growable: false);
  }

  static String? _mapCategory(String? categoryId, Set<String> categoryIds) {
    if (categoryId == null ||
        categoryIds.isEmpty ||
        categoryIds.contains(categoryId)) {
      return categoryId;
    }
    return 'other';
  }

  static List<FieldEvidenceEntity> _evidence(Object? value) {
    if (value == null) return const [];
    if (value is! List) {
      throw const FormatException('evidence không hợp lệ.');
    }
    if (value.length > _maxEvidencePerInvoice) {
      throw const FormatException(
        'Một hóa đơn vượt quá 200 bằng chứng dữ liệu được hỗ trợ.',
      );
    }
    return value
        .where((raw) {
          if (raw is! Map<String, Object?>) return true;
          return !const {
            'sellerTaxCode',
            'invoiceNumber',
            'seller_tax_code',
            'invoice_number',
          }.contains(raw['fieldName']);
        })
        .map((raw) {
          if (raw is! Map<String, Object?>) {
            throw const FormatException('Một bằng chứng dữ liệu không hợp lệ.');
          }
          return FieldEvidenceEntity(
            id: _requiredString(raw, 'id'),
            fieldName: _requiredString(raw, 'fieldName'),
            rawValue: _optionalString(raw, 'rawValue'),
            normalizedValue: _requiredString(raw, 'normalizedValue'),
            source: _invoiceSourceType(_requiredString(raw, 'source')),
            confidence: _requiredDouble(raw, 'confidence'),
            correctedByUser: raw['correctedByUser'] == true,
          );
        })
        .toList(growable: false);
  }

  static String _requiredString(Map<String, Object?> map, String key) {
    final value = map[key];
    if (value is! String || value.trim().isEmpty) {
      throw FormatException('$key bị thiếu hoặc không hợp lệ.');
    }
    return value.trim();
  }

  static String? _optionalString(Map<String, Object?> map, String key) {
    final value = map[key];
    if (value == null) return null;
    if (value is! String) throw FormatException('$key không hợp lệ.');
    final normalized = value.trim();
    return normalized.isEmpty ? null : normalized;
  }

  static int _requiredInt(Map<String, Object?> map, String key) {
    final value = _safeInteger(map[key]);
    if (value == null) {
      throw FormatException('$key không hợp lệ.');
    }
    return value;
  }

  static int? _optionalInt(Map<String, Object?> map, String key) {
    final rawValue = map[key];
    if (rawValue == null) return null;
    final value = _safeInteger(rawValue);
    if (value == null) {
      throw FormatException('$key không hợp lệ.');
    }
    return value;
  }

  static int? _safeInteger(Object? value) {
    if (value is! num || !value.isFinite || value != value.toInt()) {
      return null;
    }
    return value.abs() <= _maxSafeInteger ? value.toInt() : null;
  }

  static double _requiredDouble(Map<String, Object?> map, String key) {
    final value = map[key];
    if (value is! num || !value.isFinite) {
      throw FormatException('$key không hợp lệ.');
    }
    return value.toDouble();
  }

  static double? _optionalDouble(Map<String, Object?> map, String key) {
    final value = map[key];
    if (value == null) return null;
    if (value is! num || !value.isFinite) {
      throw FormatException('$key không hợp lệ.');
    }
    return value.toDouble();
  }

  static DateTime _requiredDate(Map<String, Object?> map, String key) {
    final value = _optionalDate(map, key);
    if (value == null) throw FormatException('$key bị thiếu.');
    return value;
  }

  static DateTime? _optionalDate(Map<String, Object?> map, String key) {
    final value = map[key];
    if (value == null) return null;
    if (value is! String) throw FormatException('$key không hợp lệ.');
    final parsed = DateTime.tryParse(value);
    if (parsed == null) throw FormatException('$key không hợp lệ.');
    return parsed;
  }

  static List<String> _stringList(Object? value) {
    if (value == null) return const [];
    if (value is! List || value.any((item) => item is! String)) {
      throw const FormatException('tags không hợp lệ.');
    }
    if (value.length > _maxTagsPerInvoice) {
      throw const FormatException('Một hóa đơn vượt quá 50 thẻ được hỗ trợ.');
    }
    return value.cast<String>().toList(growable: false);
  }

  static T _enumValue<T extends Enum>(
    List<T> values,
    String name,
    String field,
  ) {
    for (final value in values) {
      if (value.name == name) return value;
    }
    throw FormatException('$field không được hỗ trợ: $name.');
  }

  static InvoiceSourceType _invoiceSourceType(String name) {
    if (name == 'qr') return InvoiceSourceType.imageOcr;
    return _enumValue(InvoiceSourceType.values, name, 'sourceType');
  }

  static String _message(Object error) {
    if (error is FormatException) return error.message.toString();
    return error.toString();
  }
}
