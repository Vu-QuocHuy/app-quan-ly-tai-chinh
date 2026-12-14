import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/domain/extraction.dart';
import 'package:hoadon_insight/features/ingestion/domain/invoice_validator.dart';
import 'package:hoadon_insight/features/ingestion/domain/local_receipt_rule_parser.dart';
import 'package:hoadon_insight/features/ingestion/domain/receipt_field_extractor.dart';
import 'package:hoadon_insight/features/invoices/domain/invoice_models.dart';

void main() {
  final parser = LocalReceiptRuleParser();

  ExtractionInput makeInput() => ExtractionInput(
    bytes: Uint8List.fromList([1, 2, 3, 4]),
    fileName: 'receipt.jpg',
    sourceType: InvoiceSourceType.imageOcr,
  );

  group('LocalReceiptRuleParser', () {
    test('extracts seller, date, and split-column VND total accurately', () {
      const ocr = LocalOcrResponse(
        imageWidth: 768,
        imageHeight: 1024,
        detMs: 95,
        recMs: 1120,
        totalMs: 1215,
        modelName: 'ppocrv6_tiny_det+viesvtr_int8_static',
        lines: [
          LocalOcrBoxLine(
            text: 'HÓA ĐƠN BÁN LẺ',
            confidence: 0.98,
            x1: 200,
            y1: 20,
            x2: 500,
            y2: 50,
          ),
          LocalOcrBoxLine(
            text: 'BÁCH HÓA XANH',
            confidence: 0.99,
            x1: 180,
            y1: 60,
            x2: 520,
            y2: 95,
          ),
          LocalOcrBoxLine(
            text: 'Ngày bán: 14/08/2020 20:11',
            confidence: 0.97,
            x1: 60,
            y1: 140,
            x2: 460,
            y2: 170,
          ),
          LocalOcrBoxLine(
            text: 'TỔNG TIỀN PHẢI T.TOÁN',
            confidence: 0.99,
            x1: 40,
            y1: 640,
            x2: 360,
            y2: 675,
          ),
          LocalOcrBoxLine(
            text: '322.800',
            confidence: 0.996,
            x1: 560,
            y1: 642,
            x2: 700,
            y2: 676,
          ),
          LocalOcrBoxLine(
            text: 'Tiền khách đưa',
            confidence: 0.96,
            x1: 40,
            y1: 690,
            x2: 260,
            y2: 720,
          ),
          LocalOcrBoxLine(
            text: '500.000',
            confidence: 0.99,
            x1: 560,
            y1: 692,
            x2: 700,
            y2: 722,
          ),
          LocalOcrBoxLine(
            text: 'Tiền thừa',
            confidence: 0.96,
            x1: 40,
            y1: 735,
            x2: 220,
            y2: 765,
          ),
          LocalOcrBoxLine(
            text: '177.200',
            confidence: 0.98,
            x1: 560,
            y1: 737,
            x2: 700,
            y2: 767,
          ),
        ],
      );

      final result = parser.parse(ocr: ocr, input: makeInput());

      expect(result.adapterName, 'local-onnx-viesvtr');
      expect(result.invoice.sellerName, 'BÁCH HÓA XANH');
      expect(result.invoice.issuedAt, DateTime(2020, 8, 14, 20, 11)); // time kept when printed
      expect(result.invoice.totalMinor, 322800);
      expect(result.invoice.status, InvoiceStatus.needsReview);
      expect(result.invoice.lines, isEmpty);
    });

    test('normalizes spaced numbers, currency suffix, decimals, and seller prefix', () {
      const ocr = LocalOcrResponse(
        imageWidth: 800,
        imageHeight: 1000,
        detMs: 100,
        recMs: 900,
        totalMs: 1000,
        modelName: 'ppocrv6_tiny_det+viesvtr_int8_static',
        lines: [
          LocalOcrBoxLine(
            text: 'Cửa hàng: Trung Tâm Sách Ninh Diêm',
            confidence: 0.95,
            x1: 40,
            y1: 40,
            x2: 600,
            y2: 80,
          ),
          LocalOcrBoxLine(
            text: 'Ngày: 28 / 02 / 21 Giờ: 08:13',
            confidence: 0.94,
            x1: 40,
            y1: 120,
            x2: 500,
            y2: 155,
          ),
          LocalOcrBoxLine(
            text: 'Tổng cộng: 75 000đ',
            confidence: 0.98,
            x1: 40,
            y1: 600,
            x2: 400,
            y2: 640,
          ),
        ],
      );

      final result = parser.parse(ocr: ocr, input: makeInput());

      expect(result.invoice.sellerName, 'Trung Tâm Sách Ninh Diêm');
      expect(result.invoice.issuedAt, DateTime(2021, 2, 28, 8, 13));
      expect(result.invoice.totalMinor, 75000);
    });

    test('parseVndAmounts strips decimals and ignores phone numbers and dates', () {
      expect(LocalReceiptRuleParser.parseVndAmounts('16,200.00'), [16200]);
      expect(LocalReceiptRuleParser.parseVndAmounts('28,000đ'), [28000]);
      expect(LocalReceiptRuleParser.parseVndAmounts('75 000 VNĐ'), [75000]);
      expect(
        LocalReceiptRuleParser.parseVndAmounts('DT: 02839600913 14/08/2020'),
        isEmpty,
      );
    });

    test('does not return line items, but uses them internally as evidence for the total', () {
      LocalOcrBoxLine makeLine(
        String text, {
        required double x1,
        required double y1,
        required double x2,
        required double y2,
      }) => LocalOcrBoxLine(
        text: text,
        confidence: 0.98,
        x1: x1,
        y1: y1,
        x2: x2,
        y2: y2,
      );

      final ocr = LocalOcrResponse(
        modelName: 'viesvtr_int8_static',
        imageWidth: 800,
        imageHeight: 1200,
        detMs: 40,
        recMs: 120,
        totalMs: 160,
        lines: [
          makeLine('MINIMART AN AN', x1: 200, y1: 70, x2: 600, y2: 110),
          makeLine('Ngày: 15/08/2020', x1: 60, y1: 135, x2: 340, y2: 165),
          makeLine('Tên hàng', x1: 60, y1: 195, x2: 220, y2: 225),
          makeLine('Thành tiền', x1: 600, y1: 195, x2: 760, y2: 225),
          // Single-row multi-column item: 2 x 25.000 = 50.000
          makeLine('Cà phê sữa đá', x1: 60, y1: 255, x2: 300, y2: 285),
          makeLine('2', x1: 420, y1: 255, x2: 440, y2: 285),
          makeLine('25.000', x1: 500, y1: 255, x2: 580, y2: 285),
          makeLine('50.000', x1: 640, y1: 255, x2: 720, y2: 285),
          // Two-row item: name above, qty/unit/amount below
          makeLine('Trà đào cam sả', x1: 60, y1: 315, x2: 300, y2: 345),
          makeLine('1 x 45.000', x1: 420, y1: 355, x2: 540, y2: 385),
          makeLine('45.000', x1: 640, y1: 355, x2: 720, y2: 385),
          // Footer rows that must NOT enter lines
          makeLine('Tổng cộng', x1: 60, y1: 445, x2: 240, y2: 475),
          makeLine('95.000', x1: 640, y1: 445, x2: 720, y2: 475),
          makeLine('Tiền khách đưa', x1: 60, y1: 495, x2: 280, y2: 525),
          makeLine('100.000', x1: 640, y1: 495, x2: 720, y2: 525),
          makeLine('Tiền thừa', x1: 60, y1: 545, x2: 220, y2: 575),
          makeLine('5.000', x1: 640, y1: 545, x2: 720, y2: 575),
        ],
      );

      final result = parser.parse(ocr: ocr, input: makeInput());

      expect(result.invoice.totalMinor, 95000);
      expect(result.invoice.subtotalMinor, 95000);
      expect(result.invoice.lines, isEmpty, reason: 'line items are not extracted for display');
      expect(result.invoice.sellerName, 'MINIMART AN AN');

      final fields = parser.extractFields(ocr);
      expect(fields.totalConfidence, TotalConfidence.high);
      // cash 100.000 - change 5.000 = 95.000 and sum of internal lines 50.000 + 45.000 = 95.000
      expect(fields.totalEvidence, contains('khách đưa'));
      expect(fields.totalEvidence, contains('các dòng hàng'));
    });
  });

  group('date and address evidence', () {
    const lines = [
      LocalOcrBoxLine(text: 'BÁCH HÓA XANH', confidence: 0.99, x1: 180, y1: 60, x2: 520, y2: 95),
      LocalOcrBoxLine(text: 'TỔNG TIỀN', confidence: 0.99, x1: 40, y1: 640, x2: 360, y2: 675),
      LocalOcrBoxLine(text: '120.000', confidence: 0.99, x1: 560, y1: 642, x2: 700, y2: 676),
    ];
    const ocr = LocalOcrResponse(
      imageWidth: 768,
      imageHeight: 1024,
      detMs: 1,
      recMs: 1,
      totalMs: 2,
      modelName: 'test',
      lines: lines,
    );

    test('a missing date is flagged under the validator date field name', () {
      final result = parser.parse(ocr: ocr, input: makeInput());

      expect(result.invoice.issuedAt, isNull);
      final date = result.invoice.evidence.where(
        (e) => e.fieldName == InvoiceValidator.dateFieldName,
      );
      expect(date, hasLength(1));
      expect(date.single.confidence, lessThan(0.75));
      expect(date.single.normalizedValue, isNotEmpty);
      expect(
        result.invoice.evidence.any((e) => e.fieldName == 'issuedAt'),
        isFalse,
      );
    });
  });
}
