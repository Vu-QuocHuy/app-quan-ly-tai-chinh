import "package:flutter_test/flutter_test.dart";
import "package:hoadon_insight/features/ingestion/data/ai_extraction_client.dart";

void main() {
  test("serializes draft dates as local calendar dates", () {
    final draft = TransactionDraftResult(
      isTransaction: true,
      type: "expense",
      amountMinor: 125000,
      date: DateTime(2026, 9, 17),
      description: "Lunch",
      categoryId: "food",
      clarification: "",
    );

    expect(draft.toJson()["date"], "2026-09-17");
    expect(draft.isReady, isTrue);
  });

  test("unclear drafts are not ready to save", () {
    final draft = TransactionDraftResult(
      isTransaction: true,
      type: "unclear",
      amountMinor: null,
      date: null,
      description: "",
      categoryId: null,
      clarification: "How much?",
    );

    expect(draft.isReady, isFalse);
    expect(draft.toJson()["date"], isNull);
  });
}
