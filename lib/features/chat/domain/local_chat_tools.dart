import '../../invoices/domain/invoice_filters.dart';
import '../../invoices/domain/invoice_models.dart';
import '../../invoices/domain/invoice_repository.dart';
import '../../income/data/income_repository.dart';

class LocalChatTools {
  const LocalChatTools(this._repository, this._incomes);

  final InvoiceRepository _repository;
  final IncomeRepository _incomes;

  Future<List<IncomeEntry>> incomeEntries() => _incomes.watchAll().first;

  Future<List<CategoryEntity>> incomeCategories() =>
      _repository.watchIncomeCategories().first;

  Future<DashboardSnapshot> monthSummary(String monthKey) {
    return _repository.watchDashboard(monthKey).first;
  }

  Future<({DashboardSnapshot dashboard, List<BudgetEntity> budgets})>
  budgetStatus(String monthKey) async {
    final dashboardFuture = monthSummary(monthKey);
    final budgetsFuture = _repository.watchBudgets(monthKey).first;
    return (dashboard: await dashboardFuture, budgets: await budgetsFuture);
  }

  Future<SpendingInsights> spendingInsights(String monthKey) {
    return _repository.watchSpendingInsights(monthKey).first;
  }

  Future<List<CategoryEntity>> categories() {
    return _repository.watchCategories().first;
  }

  /// Most recent invoices by their own date (`issuedAt`, else `createdAt`),
  /// newest first. The repository pages by `updatedAt`, which puts an old
  /// invoice first right after a sync or an edit.
  Future<InvoicePage> recentTransactions({int limit = 10}) async {
    DateTime dateOf(InvoiceEntity invoice) =>
        invoice.issuedAt ?? invoice.createdAt;
    final items = [...await _repository.watchInvoiceSummaries().first]
      ..sort((a, b) => dateOf(b).compareTo(dateOf(a)));
    return InvoicePage(
      items: items.take(limit).toList(growable: false),
      hasMore: items.length > limit,
    );
  }

  Future<InvoicePage> searchTransactions({
    required InvoiceFilter filter,
    int limit = 10,
  }) {
    return _repository.fetchInvoicePage(filter: filter, limit: limit);
  }
}
