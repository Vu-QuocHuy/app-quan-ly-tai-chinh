import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/errors/app_exception.dart';
import 'package:hoadon_insight/features/ingestion/data/ai_extraction_client.dart';
import 'package:hoadon_insight/features/ingestion/domain/extraction.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';

void main() {
  final input = ExtractionInput(
    bytes: Uint8List.fromList([1, 2, 3]),
    fileName: 'receipt.jpg',
    sourceType: InvoiceSourceType.imageOcr,
  );

  test('parses a validated AI invoice and its item categories', () {
    final result = AiExtractionClient(enabled: false).parseResponse({
      'invoice': {
        'sellerName': 'Siêu thị Demo',
        'invoiceSymbol': null,
        'invoiceDate': '2026-09-17',
        'currencyCode': 'VND',
        'subtotalMinor': 100000,
        'taxMinor': 10000,
        'discountMinor': 5000,
        'totalMinor': 105000,
        'categoryId': 'shopping',
        'items': [
          {
            'description': 'Gạo',
            'quantity': 1,
            'unitPriceMinor': 100000,
            'taxRate': 0,
            'totalMinor': 100000,
            'categoryId': 'food',
          },
        ],
      },
      'evidence': [
        {
          'field': 'totalMinor',
          'rawValue': '110.000',
          'value': '110000',
          'confidence': 0.9,
        },
      ],
    }, input);

    expect(result.invoice.sellerName, 'Siêu thị Demo');
    expect(result.invoice.discountMinor, 5000);
    expect(result.invoice.categoryId, 'shopping');
    expect(result.invoice.lines.single.categoryId, 'food');
    expect(result.invoice.evidence.single.confidence, 0.9);
    expect(result.invoice.status, InvoiceStatus.needsReview);
  });

  test('maps unsupported invoice and item categories to Khác', () {
    final response = _validResponse();
    final invoice = response['invoice'] as Map<String, dynamic>;
    invoice['categoryId'] = 'pet-care';
    invoice['items'] = [
      {
        'description': 'Thức ăn cho mèo',
        'quantity': 1,
        'unitPriceMinor': 50000,
        'taxRate': 0,
        'totalMinor': 50000,
        'categoryId': 'pet-supplies',
      },
    ];

    final result = AiExtractionClient(
      enabled: false,
    ).parseResponse(response, input);

    expect(result.invoice.categoryId, 'other');
    expect(result.invoice.lines.single.categoryId, 'other');
  });

  test('treats a missing discount from older AI responses as zero', () {
    final response = _validResponse();
    (response['invoice'] as Map<String, dynamic>).remove('discountMinor');
    final result = AiExtractionClient(
      enabled: false,
    ).parseResponse(response, input);
    expect(result.invoice.discountMinor, 0);
  });

  group('slim extract response (no lines, no category)', () {
    Map<String, dynamic> slimResponse() => <String, dynamic>{
      'invoice': <String, dynamic>{
        'sellerName': 'WinMart',
        'sellerAddress': '12 Lê Lợi, Quận 1, TP.HCM',
        'invoiceDate': '2020-08-09T18:55:02',
        'currencyCode': 'VND',
        'subtotalMinor': 100000,
        'taxMinor': 0,
        'discountMinor': 5000,
        'totalMinor': 95000,
      },
      'evidence': [
        {
          'field': 'sellerAddress',
          'rawValue': '12 Lê Lợi, Quận 1, TP.HCM',
          'value': '12 Lê Lợi, Quận 1, TP.HCM',
          'confidence': 0.75,
        },
      ],
    };

    test('accepts a response without items or categoryId', () {
      final result = AiExtractionClient(
        enabled: false,
      ).parseResponse(slimResponse(), input);
      final invoice = result.invoice;
      expect(invoice.sellerName, 'WinMart');
      expect(invoice.sellerAddress, '12 Lê Lợi, Quận 1, TP.HCM');
      expect(invoice.issuedAt, DateTime(2020, 8, 9, 18, 55, 2));
      expect(invoice.totalMinor, 95000);
      expect(invoice.lines, isEmpty);
      expect(invoice.categoryId, isNull);
      expect(invoice.evidence.single.fieldName, 'sellerAddress');
      expect(invoice.status, InvoiceStatus.needsReview);
      expect(result.warnings, isEmpty);
    });

    test('keeps a date-only invoiceDate at local midnight', () {
      final response = slimResponse();
      (response['invoice'] as Map<String, dynamic>)['invoiceDate'] =
          '2026-09-17';
      final result = AiExtractionClient(
        enabled: false,
      ).parseResponse(response, input);
      expect(result.invoice.issuedAt, DateTime(2026, 9, 17));
    });

    test('null or blank sellerAddress becomes null', () {
      final client = AiExtractionClient(enabled: false);
      for (final value in <Object?>[null, '   ']) {
        final response = slimResponse();
        (response['invoice'] as Map<String, dynamic>)['sellerAddress'] = value;
        expect(
          client.parseResponse(response, input).invoice.sellerAddress,
          isNull,
        );
      }
    });

    test('rejects a malformed or oversized sellerAddress', () {
      final client = AiExtractionClient(enabled: false);
      for (final value in <Object?>[42, 'a' * 1001]) {
        final response = slimResponse();
        (response['invoice'] as Map<String, dynamic>)['sellerAddress'] = value;
        expect(
          () => client.parseResponse(response, input),
          throwsA(isA<ExtractionException>()),
        );
      }
    });

    test('responses with lines still parse and have no address', () {
      final result = AiExtractionClient(
        enabled: false,
      ).parseResponse(_validResponse(), input);
      expect(result.invoice.sellerAddress, isNull);
      expect(result.invoice.categoryId, 'other');
    });
  });

  test('rejects malformed AI amounts and nested collections', () {
    final client = AiExtractionClient(enabled: false);
    final invalidAmount = _validResponse();
    (invalidAmount['invoice'] as Map<String, dynamic>)['totalMinor'] = 10.5;
    expect(
      () => client.parseResponse(invalidAmount, input),
      throwsA(isA<ExtractionException>()),
    );

    final excessiveItems = _validResponse();
    (excessiveItems['invoice']
        as Map<String, dynamic>)['items'] = List.generate(
      201,
      (index) => {
        'description': 'Mặt hàng $index',
        'quantity': 1,
        'unitPriceMinor': 1,
        'taxRate': 0,
        'totalMinor': 1,
        'categoryId': 'other',
      },
    );
    expect(
      () => client.parseResponse(excessiveItems, input),
      throwsA(isA<ExtractionException>()),
    );
  });
}

Map<String, dynamic> _validResponse() => {
  'invoice': {
    'sellerName': 'Cửa hàng',
    'invoiceSymbol': null,
    'invoiceDate': null,
    'currencyCode': 'VND',
    'subtotalMinor': 1,
    'taxMinor': 0,
    'discountMinor': 0,
    'totalMinor': 1,
    'categoryId': 'other',
    'items': <Object?>[],
  },
  'evidence': <Object?>[],
};
