import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/data/local_onnx_ocr_service.dart';
import 'package:hoadon_insight/features/ingestion/domain/receipt_field_extractor.dart';

/// Each test below mirrors a failure family found on the dev set (see
/// docs/ai-optimization/ocr-4-truong-ke-hoach-trien-khai.md section 1).
LocalOcrBoxLine box(String text, double x1, double y, {double x2 = 0, double h = 22}) =>
    LocalOcrBoxLine(
      text: text,
      confidence: 0.97,
      x1: x1,
      y1: y - h / 2,
      x2: x2 == 0 ? x1 + 20.0 * text.length.clamp(2, 12) : x2,
      y2: y + h / 2,
    );

LocalOcrResponse ocrOf(List<LocalOcrBoxLine> lines, {int h = 1200}) => LocalOcrResponse(
  modelName: 'test',
  imageWidth: 800,
  imageHeight: h,
  detMs: 0,
  recMs: 0,
  totalMs: 0,
  lines: lines,
);

void main() {
  const extractor = ReceiptFieldExtractor();
  final now = DateTime(2026, 12, 11);

  test('reads printed dates and rejects impossible calendar days', () {
    DateTime? parse(String text) => extractor.extract(ocrOf([box(text, 20, 90)]), now: now).issuedAt;
    expect(parse('15 Feb 21 12:18'), DateTime(2021, 2, 15, 12, 18));
    expect(parse('12/18/2020 09:31'), DateTime(2020, 12, 18, 9, 31));
    expect(parse('30/1172020'), DateTime(2020, 11, 30));
    expect(parse('31 Feb 21'), isNull);
  });

  test('rejects document titles and print times as merchant', () {
    final receipt = ocrOf([box('PHIEU TINH TIEN', 20, 40), box('In lúc: 17:35', 20, 80)]);
    expect(extractor.extract(receipt).sellerName, isEmpty);
  });

  group('total', () {
    test('uses payable amount after discount', () {
      final receipt = ocrOf([
        box('Tổng tiền hàng', 20, 600), box('65.000', 500, 600),
        box('Tiền phải trả', 20, 680), box('52.000', 500, 680),
      ]);
      expect(extractor.extract(receipt).totalMinor, 52000);
    });

    test('keeps a thousands group separated by comma and whitespace', () {
      final receipt = ocrOf([box('Tổng cộng', 20, 600), box('55, 000', 500, 600)]);
      expect(extractor.extract(receipt).totalMinor, 55000);
    });

    test('cash tendered under "Tổng cộng" is not the total (Co.opmart column layout)', () {
      // labels in the left column, values in the right column, rows slightly offset
      final f = extractor.extract(ocrOf([
        box('Tổng số:', 100, 600), box('65,000', 560, 604),
        box('Tổng cộng :', 100, 640), box('', 560, 644),
        box('Tiền khách trả:', 100, 680), box('500,000', 560, 684),
        box('Tiền trả lại VND:', 100, 720), box('435,000', 560, 724),
      ]), now: now);
      expect(f.totalMinor, 65000);
      expect(f.totalConfidence, TotalConfidence.high);
    });

    test('negative discount and loyalty-point lines are never the total (VinMart)', () {
      final f = extractor.extract(ocrOf([
        box('TỔNG TIỀN PHẢI T.TOÁN', 100, 600), box('24.700', 560, 601),
        box('TỔNG TIỀN ĐÃ GIẢM', 100, 640), box('-4.600', 560, 641),
        box('TIỀN KHÁCH TRẢ', 100, 680), box('24.700', 560, 681),
        box('TIỀN TRẢ LẠI', 100, 720), box('0', 560, 721),
        box('Điểm tích (1.000VND=1 điểm)', 100, 800),
      ]), now: now);
      expect(f.totalMinor, 24700);
      expect(f.totalConfidence, TotalConfidence.high);
    });

    test('a printed 0 change claims its row, so the amount above it is not linked', () {
      final f = extractor.extract(ocrOf([
        box('TỔNG TIỀN PHẢI T.TOÁN', 100, 600), box('160.000', 560, 601),
        box('TIỀN KHÁCH TRẢ', 100, 640), box('160.000', 560, 641),
        box('TIỀN MẶT', 100, 680), box('110.000', 560, 681),
        box('VinID', 100, 720), box('50.000', 560, 721),
        box('TIỀN TRẢ LẠI', 100, 760), box('0', 560, 761),
      ]), now: now);
      expect(f.totalMinor, 160000);
    });

    test('document titles such as "HÓA ĐƠN THANH TOÁN" are not total labels', () {
      final f = extractor.extract(ocrOf([
        box('HÓA ĐƠN THANH TOÁN', 100, 100, x2: 500), box('35.000', 600, 101),
        box('Tổng cộng', 100, 600), box('65.000', 560, 601),
      ]), now: now);
      expect(f.totalMinor, 65000);
    });

    test('OCR-garbled label and repeated total are still recognised', () {
      final f = extractor.extract(ocrOf([
        box('nong tien phai t.toan', 100, 600, x2: 420), box('42.000', 560, 601),
        box('TIỀN KHÁCH TRẢ', 100, 640), box('42.000', 560, 641),
      ]), now: now);
      expect(f.totalMinor, 42000);
    });

    test('subtotal - discount + tax arithmetic selects the total', () {
      final f = extractor.extract(ocrOf([
        box('Cộng tiền hàng', 100, 500), box('100.000', 560, 501),
        box('Chiết khấu', 100, 540), box('10.000', 560, 541),
        box('VAT 10%', 100, 580), box('9.000', 560, 581),
        box('Tổng cộng', 100, 620), box('99.000', 560, 621),
      ]), now: now);
      expect(f.totalMinor, 99000);
      expect(f.totalConfidence, TotalConfidence.high);
    });

    test('without any label the answer is low confidence (the user is asked to check it)', () {
      final f = extractor.extract(ocrOf([
        box('Trà sữa', 100, 500), box('32.000', 560, 501),
      ]), now: now);
      expect(f.totalConfidence, TotalConfidence.low);
    });
  });

  group('date', () {
    test('recovers broken digits only with a full dotted year or a labelled clock', () {
      DateTime? parse(String raw) => extractor.extract(ocrOf([box(raw, 20, 90)]), now: now).issuedAt;
      expect(parse('2.8.02.2)21 09.46')?.day, 28);
      expect(parse('Ngày: 11/03021Giờ12:07')?.month, 3);
      expect(parse('Mã đơn 11/03021'), isNull);
    });

    test('repairs broken years and keeps ambiguous dates day-first', () {
      DateTime? parse(String raw) => extractor.extract(ocrOf([box(raw, 20, 90)]), now: now).issuedAt;
      expect(parse('26.02.2)21 19:20'), DateTime(2021, 2, 26, 19, 20));
      expect(parse('28.02.2 021'), DateTime(2021, 2, 28));
      expect(parse('Date: 01/29/21'), DateTime(2021, 1, 29));
      expect(parse('Date: 01/02/2021'), DateTime(2021, 2, 1));
      expect(parse('31.02.2)21'), isNull);
    });

    test('time printed before the date does not break parsing', () {
      final f = extractor.extract(ocrOf([box('Thời gian: 18:55:02 - 09/08/2020', 100, 200, x2: 600)]), now: now);
      expect(f.issuedAt, DateTime(2020, 8, 9, 18, 55));
    });

    test('garbled separators and a glued time are tolerated', () {
      expect(extractor.extract(ocrOf([box('02.10.202015.30', 100, 200)]), now: now).issuedAt?.day, 2);
      expect(extractor.extract(ocrOf([box('Thời gian:01.10202009 04', 100, 200, x2: 500)]), now: now).issuedAt?.month, 10);
    });

    test('labelled date wins over other dates (expiry, hotline)', () {
      final f = extractor.extract(ocrOf([
        box('HSD: 01/01/2021', 100, 100),
        box('Ngày bán: 14/08/2020 19:55', 100, 150, x2: 500),
      ]), now: now);
      expect(f.issuedAt?.year, 2020);
      expect(f.issuedAt?.day, 14);
    });
  });

  group('seller and address', () {
    test('known chain beats a street-like first line; branch lines become the address', () {
      final f = extractor.extract(ocrOf([
        box('VM+ QNH Tổ 7, Khu Minh Tiến A', 100, 100, x2: 600),
        box('VinCommerce', 100, 130, x2: 400),
        box('Số 583 Km9 đường Nguyễn Trãi', 100, 160, x2: 600),
        box('P. Văn Quán, Q. Hà Đông, TP HN', 100, 190, x2: 600),
        box('HÓA ĐƠN BÁN HÀNG', 100, 300, x2: 500),
      ]), now: now);
      expect(f.sellerName, 'VinCommerce');
      expect(f.sellerAddress, contains('Nguyễn Trãi'));
    });

    test('a shop called "PHO MO" is not dropped because "pho" looks like a street word', () {
      final f = extractor.extract(ocrOf([
        box('PHỐ MỎ', 100, 100),
        box('Tổ 7 khu Tân Lập 4 - P.Cẩm Thủy', 100, 140, x2: 600),
        box('HÓA ĐƠN BÁN HÀNG', 100, 300, x2: 500),
        box('Tổng cộng', 100, 700), box('30.000', 560, 701),
      ]), now: now);
      expect(f.sellerName, 'PHỐ MỎ');
    });

    test('header band is measured on the text block, not the whole photo', () {
      final f = extractor.extract(ocrOf([
        box('MINIMART ANAN', 100, 443, x2: 500),
        box('Chợ Sủi Phú Thị Gia Lâm', 100, 494, x2: 500),
        box('HÓA ĐƠN BÁN HÀNG', 100, 578, x2: 500),
        box('Tổng cộng', 100, 900), box('35.000', 560, 901),
      ]), now: now);
      expect(f.sellerName, 'MINIMART ANAN');
      expect(f.sellerAddress, contains('Gia Lâm'));
    });
  });

  group('regressions found by the label audit (dev set, v13 -> v16)', () {
    test('value column skewed half a row above the label column (kvcfd)', () {
      // the "0" printed under 13.000 is closer to the total label than 13.000 itself
      final f = extractor.extract(ocrOf([
        box('Mirinda chai 330ml T24', 100, 360, x2: 400), box('6.500', 560, 370),
        box('TỔNG TIỀN PHẢI T.TOÁN', 100, 454, x2: 380), box('13.000', 560, 443),
        box('TỔNG TIỀN Ã GIẢM', 100, 473, x2: 380), box('0', 560, 461),
        box('TIỀN KHÁCH TRẢ', 100, 492, x2: 380), box('13.000', 560, 480),
        box('TIỀN MẶT', 100, 512, x2: 380), box('13.000', 560, 499),
        box('TIỀN TRẢ LẠI', 100, 531, x2: 380), box('0', 560, 518),
      ], h: 1024), now: now);
      expect(f.totalMinor, 13000);
    });

    test('a thank-you sentence is not read as a "khách đưa" label', () {
      final f = extractor.extract(ocrOf([
        box('Tong so tien thanh toan:', 100, 580, x2: 400), box('57,000.00', 560, 582),
        box('Tien mat', 100, 720, x2: 250), box('57,000.00', 560, 722),
        box('Tran trong cam on Quy Khach da den mua', 100, 1100, x2: 700),
        box('27938', 600, 1200),
      ]), now: now);
      expect(f.totalMinor, 57000);
    });

    test('"Thành tiền: 85,000" under the items is a total, the column header is not', () {
      final f = extractor.extract(ocrOf([
        box('Thành tiền', 100, 300, x2: 260), box('Đơn giá', 300, 300, x2: 400), box('SL', 420, 300, x2: 450),
        box('Bánh mì', 100, 340, x2: 260), box('30,000', 560, 342),
        box('Thành tiền: 85,000', 100, 700, x2: 500),
      ]), now: now);
      expect(f.totalMinor, 85000);
    });

    test('three line-item amounts that add up are not a cash/change triple', () {
      final f = extractor.extract(ocrOf([
        box('Trà 450ml', 100, 450, x2: 300), box('25.500', 560, 452),
        box('Trà đào', 100, 480, x2: 300), box('17.000', 560, 482),
        box('Trà chanh', 100, 510, x2: 300), box('8.500', 560, 512),
        box('TỔNG TIỀN PHẢI T.TOÁN', 100, 650, x2: 380), box('39.000', 560, 651),
        box('TIỀN KHÁCH TRẢ', 100, 690, x2: 380), box('39.000', 560, 691),
        box('TIỀN TRẢ LẠI', 100, 730, x2: 380), box('0', 560, 731),
      ]), now: now);
      expect(f.totalMinor, 39000);
    });

    test('dates: dot separators, slash read as "1", time before date', () {
      DateTime? dateOf(String t) =>
          extractor.extract(ocrOf([box(t, 100, 200, x2: 600)]), now: now).issuedAt;
      expect(dateOf('Thời gian:01.10.2020 13.18')?.month, 10);
      expect(dateOf('Thời gian:01.10:202008.35')?.day, 1);
      expect(dateOf('Số GD: 000AB2212008004024 Ngày: 16108/2020-18:36')?.day, 16);
      expect(dateOf('Thời gian 09 50:24 - 13/08/2020')?.day, 13);
      expect(dateOf('18:55:02 - 09/08/2020')?.day, 9);
      expect(dateOf('21 Th5, 2020 12:24:09'), DateTime(2020, 5, 21, 12, 24));
      expect(dateOf('NGAY: 13/08/2620'), DateTime(2020, 8, 13));
    });

    test('does not parse 1000 inside 54.1000 and handles negative change (000123 layout)', () {
      final f1 = extractor.extract(ocrOf([
        box('TONGCONG', 100, 960, x2: 500), box('54.1000', 800, 962),
        box('TIEN MAT (VND)', 100, 1229, x2: 490), box('70.000d', 800, 1246),
        box('TIEN THOI LAI', 100, 1306, x2: 470), box('-15.900d', 800, 1331),
      ], h: 2000), now: now);
      expect(f1.totalMinor, isNot(1000));

      final f2 = extractor.extract(ocrOf([
        box('TONGCONG', 100, 960, x2: 500), box('54.100', 800, 962),
        box('TIEN KHACH TRA', 100, 1229, x2: 490), box('70.000d', 800, 1246),
        box('TIEN THOI LAI', 100, 1306, x2: 470), box('-15.900d', 800, 1331),
      ], h: 2000), now: now);
      expect(f2.totalMinor, 54100);
    });
  });
}
