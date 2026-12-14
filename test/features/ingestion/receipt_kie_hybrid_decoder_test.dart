import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/domain/receipt_field_extractor.dart';

void main() {
  const extractor = ReceiptFieldExtractor();

  group('LocalOcrResponse KIE parsing', () {
    test('parses kieMs, rotation, and 6-class kieProbs from platform map', () {
      final resp = LocalOcrResponse.fromMap(<Object?, Object?>{
        'imageWidth': 800,
        'imageHeight': 1200,
        'rotation': 90,
        'detMs': 40,
        'recMs': 180,
        'kieMs': 42,
        'totalMs': 262,
        'modelName': 'ppocrv6_tiny_det+viesvtr_int8_static+layout_kie_int8',
        'lines': <Object?>[
          <Object?, Object?>{
            'text': 'WINMART+',
            'confidence': 0.96,
            'x1': 120,
            'y1': 40,
            'x2': 420,
            'y2': 80,
            'kieProbs': <double>[0.02, 0.94, 0.01, 0.01, 0.01, 0.01],
          },
        ],
      });

      expect(resp.rotation, 90);
      expect(resp.kieMs, 42);
      expect(resp.totalMs, 262);
      expect(resp.hasKieProbs, isTrue);
      expect(resp.lines.single.kieProbs, hasLength(6));
      expect(resp.lines.single.kieProbs![1], closeTo(0.94, 1e-6));
    });

    test('hasKieProbs is false when kieProbs is absent', () {
      final resp = LocalOcrResponse.fromMap(<Object?, Object?>{
        'imageWidth': 800,
        'imageHeight': 1200,
        'detMs': 40,
        'recMs': 180,
        'totalMs': 220,
        'lines': <Object?>[
          <Object?, Object?>{
            'text': 'WINMART+',
            'confidence': 0.96,
            'x1': 120,
            'y1': 40,
            'x2': 420,
            'y2': 80,
          },
        ],
      });

      expect(resp.hasKieProbs, isFalse);
      expect(resp.kieMs, 0);
      expect(resp.lines.single.kieProbs, isNull);
    });
  });

  group('ReceiptFieldExtractor Hybrid KIE decoder', () {
    test('extracts seller, multi-line address, timestamp, and total with key bonus + anti-cash guard', () {
      final ocr = LocalOcrResponse(
        imageWidth: 1000,
        imageHeight: 1000,
        detMs: 45,
        recMs: 210,
        kieMs: 43,
        totalMs: 298,
        modelName: 'ppocrv6_tiny_det+viesvtr_int8_static+layout_kie_int8',
        lines: const [
          // Noisy slogan above seller (OTHER)
          LocalOcrBoxLine(
            text: 'HOA DON BAN LE',
            confidence: 0.95,
            x1: 200,
            y1: 20,
            x2: 750,
            y2: 50,
            kieProbs: [0.95, 0.02, 0.01, 0.01, 0.005, 0.005],
          ),
          // Seller
          LocalOcrBoxLine(
            text: 'Cửa hàng: PHUC LONG COFFEE & TEA',
            confidence: 0.97,
            x1: 120,
            y1: 65,
            x2: 820,
            y2: 105,
            kieProbs: [0.02, 0.93, 0.02, 0.01, 0.01, 0.01],
          ),
          // Multi-line address (intentionally unsorted to verify reading order)
          LocalOcrBoxLine(
            text: 'Quận 1, TP. Hồ Chí Minh',
            confidence: 0.94,
            x1: 120,
            y1: 155,
            x2: 780,
            y2: 185,
            kieProbs: [0.05, 0.01, 0.89, 0.02, 0.01, 0.02],
          ),
          LocalOcrBoxLine(
            text: 'Địa chỉ: 42 Ngô Đức Kế',
            confidence: 0.96,
            x1: 120,
            y1: 115,
            x2: 720,
            y2: 145,
            kieProbs: [0.03, 0.01, 0.92, 0.02, 0.01, 0.01],
          ),
          // Timestamp
          LocalOcrBoxLine(
            text: 'Ngày: 15/03/2026 14:25',
            confidence: 0.96,
            x1: 100,
            y1: 210,
            x2: 550,
            y2: 240,
            kieProbs: [0.04, 0.01, 0.01, 0.92, 0.01, 0.01],
          ),
          // TOTAL_KEY + TOTAL_VAL on the same row
          LocalOcrBoxLine(
            text: 'Tổng cộng',
            confidence: 0.95,
            x1: 100,
            y1: 720,
            x2: 360,
            y2: 755,
            kieProbs: [0.05, 0.01, 0.01, 0.01, 0.90, 0.02],
          ),
          LocalOcrBoxLine(
            text: '135,000',
            confidence: 0.98,
            x1: 680,
            y1: 722,
            x2: 880,
            y2: 755,
            kieProbs: [0.06, 0.01, 0.01, 0.01, 0.03, 0.88],
          ),
          // Cash tendered row with a larger number and misleading moderate p_val
          LocalOcrBoxLine(
            text: 'Tiền khách đưa',
            confidence: 0.95,
            x1: 100,
            y1: 785,
            x2: 400,
            y2: 815,
            kieProbs: [0.92, 0.01, 0.01, 0.01, 0.03, 0.02],
          ),
          LocalOcrBoxLine(
            text: '200,000',
            confidence: 0.97,
            x1: 680,
            y1: 787,
            x2: 880,
            y2: 815,
            kieProbs: [0.30, 0.01, 0.01, 0.01, 0.02, 0.65],
          ),
        ],
      );

      final fields = extractor.extract(ocr, now: DateTime(2026, 4, 1));

      expect(fields.sellerName, 'PHUC LONG COFFEE & TEA');
      expect(fields.sellerConfidence, greaterThanOrEqualTo(0.90));
      expect(fields.sellerAddress, '42 Ngô Đức Kế, Quận 1, TP. Hồ Chí Minh');
      expect(fields.issuedAt, DateTime(2026, 3, 15, 14, 25));
      expect(fields.totalMinor, 135000);
      expect(fields.totalConfidence, TotalConfidence.high);
      expect(fields.totalEvidence, contains('Layout-mMiniLM KIE INT8'));
    });

    test('falls back to Rule v17 per-field when KIE outputs low probs for a field', () {
      final ocr = LocalOcrResponse(
        imageWidth: 1000,
        imageHeight: 1000,
        detMs: 40,
        recMs: 180,
        kieMs: 40,
        totalMs: 260,
        modelName: 'ppocrv6_tiny_det+viesvtr_int8_static+layout_kie_int8',
        lines: const [
          // Seller has strong KIE prob
          LocalOcrBoxLine(
            text: 'HIGHLANDS COFFEE',
            confidence: 0.97,
            x1: 150,
            y1: 50,
            x2: 700,
            y2: 90,
            kieProbs: [0.05, 0.91, 0.01, 0.01, 0.01, 0.01],
          ),
          // Date has OTHER prob -> should fall back to Rule v17 date parser
          LocalOcrBoxLine(
            text: 'Ngày: 20/02/2026 09:10',
            confidence: 0.95,
            x1: 100,
            y1: 160,
            x2: 500,
            y2: 190,
            kieProbs: [0.96, 0.01, 0.01, 0.01, 0.005, 0.005],
          ),
          // Total has OTHER prob -> should fall back to Rule v17 total extractor
          LocalOcrBoxLine(
            text: 'Tổng tiền thanh toán',
            confidence: 0.96,
            x1: 100,
            y1: 700,
            x2: 450,
            y2: 735,
            kieProbs: [0.95, 0.01, 0.01, 0.01, 0.01, 0.01],
          ),
          LocalOcrBoxLine(
            text: '79.000',
            confidence: 0.98,
            x1: 680,
            y1: 702,
            x2: 880,
            y2: 735,
            kieProbs: [0.95, 0.01, 0.01, 0.01, 0.01, 0.01],
          ),
        ],
      );

      final fields = extractor.extract(ocr, now: DateTime(2026, 4, 1));

      expect(fields.sellerName, 'HIGHLANDS COFFEE');
      expect(fields.issuedAt, DateTime(2026, 2, 20, 9, 10));
      expect(fields.totalMinor, 79000);
      expect(fields.totalEvidence, isNot(contains('Layout-mMiniLM KIE INT8')));
    });
  });
}
