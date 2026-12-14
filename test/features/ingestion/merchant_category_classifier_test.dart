import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/features/ingestion/domain/merchant_category_classifier.dart';

void main() {
  const merchants = MerchantCategoryClassifier();

  test('matches merchant-rules-v1 for typical sellers', () {
    expect(merchants.classify('Highlands Coffee Quận 1'), 'food');
    expect(merchants.classify('NHÀ HÀNG Biển Đông'), 'food');
    expect(merchants.classify('Grab Vietnam'), 'transport');
    expect(merchants.classify('Cửa hàng xăng dầu số 5'), 'transport');
    expect(merchants.classify('Điện lực Hà Nội'), 'utilities');
    expect(merchants.classify('Nhà thuốc Long Châu'), 'health');
    expect(merchants.classify('CGV Cinema'), 'entertainment');
    expect(merchants.classify('Vincom Mall'), 'shopping');
  });

  test('returns null when no rule matches (server would answer other)', () {
    expect(merchants.classify('Công ty TNHH ABC'), isNull);
    expect(merchants.classify('   '), isNull);
  });
}
