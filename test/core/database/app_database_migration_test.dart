import 'dart:io';

import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:hoadon_insight/core/database/app_database.dart';

void main() {
  test('migrates v1 invoices and removes retired identifiers', () async {
    final database = AppDatabase(
      NativeDatabase.memory(
        setup: (sqlite) {
          sqlite.execute('''
            CREATE TABLE categories (
              id TEXT NOT NULL PRIMARY KEY,
              name TEXT NOT NULL,
              icon_name TEXT NOT NULL,
              color_value INTEGER NOT NULL,
              is_system INTEGER NOT NULL DEFAULT 1
            )
          ''');
          sqlite.execute('''
            CREATE TABLE invoices (
              id TEXT NOT NULL PRIMARY KEY,
              seller_name TEXT NOT NULL,
              seller_tax_code TEXT NULL,
              invoice_number TEXT NULL,
              invoice_symbol TEXT NULL,
              issued_at INTEGER NULL,
              currency_code TEXT NOT NULL DEFAULT 'VND',
              subtotal_minor INTEGER NOT NULL DEFAULT 0,
              tax_minor INTEGER NOT NULL DEFAULT 0,
              total_minor INTEGER NOT NULL DEFAULT 0,
              source_type TEXT NOT NULL,
              source_hash TEXT NULL UNIQUE,
              status TEXT NOT NULL,
              category_id TEXT NULL REFERENCES categories(id) ON DELETE SET NULL,
              created_at INTEGER NOT NULL,
              updated_at INTEGER NOT NULL,
              confirmed_at INTEGER NULL
            )
          ''');
          sqlite.execute('''
            CREATE TABLE budgets (
              id TEXT NOT NULL PRIMARY KEY,
              month_key TEXT NOT NULL,
              category_id TEXT NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
              limit_minor INTEGER NOT NULL,
              UNIQUE(month_key, category_id)
            )
          ''');
          sqlite.execute(
            "INSERT INTO invoices (id, seller_name, currency_code, "
            "subtotal_minor, tax_minor, total_minor, source_type, status, "
            "created_at, updated_at, seller_tax_code, invoice_number) VALUES "
            "('legacy', 'Legacy Store', 'VND', 10, 0, 10, 'manual', "
            "'confirmed', 1788048000, 1788048000, 'TAX-01', 'HD-01')",
          );
          sqlite.userVersion = 1;
        },
      ),
    );
    addTearDown(database.close);

    final legacy = await database
        .customSelect(
          'SELECT search_text, tags_json, sync_state, revision FROM invoices '
          "WHERE id = 'legacy'",
        )
        .getSingle();
    final indexes = await database
        .customSelect("SELECT name FROM sqlite_master WHERE type = 'index'")
        .get();
    final invoiceColumns = await database
        .customSelect('PRAGMA table_info(invoices)')
        .get();

    final searchText = legacy.read<String>('search_text');
    expect(searchText, contains('legacy store'));
    expect(searchText, isNot(contains('tax-01')));
    expect(searchText, isNot(contains('hd-01')));
    expect(legacy.read<String>('tags_json'), '[]');
    expect(legacy.read<String>('sync_state'), 'localOnly');
    expect(legacy.read<int>('revision'), 1);
    final columnNames = invoiceColumns.map((row) => row.read<String>('name'));
    expect(columnNames, isNot(contains('seller_tax_code')));
    expect(columnNames, isNot(contains('invoice_number')));
    expect(columnNames, contains('seller_address'));
    expect(
      indexes.map((row) => row.read<String>('name')),
      containsAll([
        'idx_invoices_updated_id',
        'idx_invoices_status_issued',
        'idx_outbox_state_available',
        'idx_import_jobs_state_retry',
      ]),
    );
  });

  test(
    'migrates v6 databases where retired columns are already absent',
    () async {
      final directory = await Directory.systemTemp.createTemp(
        'invoice-migration-',
      );
      final file = File('${directory.path}/database.sqlite');
      AppDatabase? database;
      try {
        database = AppDatabase(NativeDatabase(file));
        await database.customSelect('SELECT id FROM invoices').get();
        await database.customStatement('''
        INSERT INTO invoices (
          id, seller_name, currency_code, source_type, status,
          search_text, created_at, updated_at
        ) VALUES ('existing', 'Corner Shop', 'VND', 'manual', 'confirmed',
          'corner shop', 1788048000000, 1788048000000)
      ''');
        await database.customStatement('PRAGMA user_version = 6');
        await database.close();

        database = AppDatabase(NativeDatabase(file));
        final invoice = await database
            .customSelect(
              "SELECT search_text FROM invoices WHERE id = 'existing'",
            )
            .getSingle();
        expect(invoice.read<String>('search_text'), 'corner shop');
      } finally {
        await database?.close();
        await directory.delete(recursive: true);
      }
    },
  );

  test('adds a nullable seller address to v14 invoices', () async {
    final directory = await Directory.systemTemp.createTemp(
      'invoice-address-migration-',
    );
    final file = File('${directory.path}/database.sqlite');
    AppDatabase? database;
    try {
      database = AppDatabase(NativeDatabase(file));
      await database.customStatement('''
        INSERT INTO invoices (
          id, seller_name, currency_code, source_type, status,
          search_text, created_at, updated_at
        ) VALUES ('existing', 'Corner Shop', 'VND', 'manual', 'confirmed',
          'corner shop', 1788048000000, 1788048000000)
      ''');
      // Dựng lại DB đúng như schema v14: chưa có cột seller_address.
      await database.customStatement(
        'ALTER TABLE invoices DROP COLUMN seller_address',
      );
      await database.customStatement('PRAGMA user_version = 14');
      await database.close();

      database = AppDatabase(NativeDatabase(file));
      final columns =
          (await database.customSelect('PRAGMA table_info(invoices)').get())
              .map((row) => row.read<String>('name'));
      expect(columns, contains('seller_address'));
      final row = await database
          .customSelect(
            "SELECT seller_name, seller_address FROM invoices "
            "WHERE id = 'existing'",
          )
          .getSingle();
      expect(row.read<String>('seller_name'), 'Corner Shop');
      expect(row.read<String?>('seller_address'), isNull);
      await database.customStatement(
        "UPDATE invoices SET seller_address = '1 Đường A' WHERE id = 'existing'",
      );
    } finally {
      await database?.close();
      await directory.delete(recursive: true);
    }
  });

  test('adds an income source to v10 rows without losing their data', () async {
    final directory = await Directory.systemTemp.createTemp(
      'income-migration-',
    );
    final file = File('${directory.path}/database.sqlite');
    AppDatabase? database;
    try {
      database = AppDatabase(NativeDatabase(file));
      await database.customSelect('SELECT id FROM incomes').get();
      await database.customStatement('''
        INSERT INTO incomes (id, amount_minor, received_at, updated_at)
        VALUES ('legacy-income', 125000, 1791504000000, 1791504000000)
      ''');
      await database.customStatement('ALTER TABLE incomes DROP COLUMN source');
      await database.customStatement('PRAGMA user_version = 10');
      await database.close();

      database = AppDatabase(NativeDatabase(file));
      final income = await database
          .customSelect(
            "SELECT amount_minor, source FROM incomes WHERE id = 'legacy-income'",
          )
          .getSingle();
      expect(income.read<int>('amount_minor'), 125000);
      expect(income.read<String>('source'), 'unclassified');
    } finally {
      await database?.close();
      await directory.delete(recursive: true);
    }
  });

  test(
    'resumes v10 migration when source was added before version update',
    () async {
      final directory = await Directory.systemTemp.createTemp(
        'income-partial-migration-',
      );
      final file = File('${directory.path}/database.sqlite');
      AppDatabase? database;
      try {
        database = AppDatabase(NativeDatabase(file));
        await database.customSelect('SELECT id FROM incomes').get();
        await database.customStatement('''
        INSERT INTO incomes (id, amount_minor, source, received_at, updated_at)
        VALUES ('partial-income', 250000, 'fixed', 1791504000000, 1791504000000)
      ''');
        await database.customStatement('PRAGMA user_version = 10');
        await database.close();

        database = AppDatabase(NativeDatabase(file));
        final income = await database
            .customSelect(
              "SELECT amount_minor, source FROM incomes WHERE id = 'partial-income'",
            )
            .getSingle();
        expect(income.read<int>('amount_minor'), 250000);
        expect(income.read<String>('source'), 'fixed');
      } finally {
        await database?.close();
        await directory.delete(recursive: true);
      }
    },
  );

  test(
    'adds income categories to v11 data without losing income values',
    () async {
      final directory = await Directory.systemTemp.createTemp(
        'income-category-migration-',
      );
      final file = File('${directory.path}/database.sqlite');
      AppDatabase? database;
      try {
        database = AppDatabase(NativeDatabase(file));
        await database.customSelect('SELECT id FROM incomes').get();
        await database.customStatement('''
        INSERT INTO incomes (
          id, amount_minor, source, received_at, updated_at
        ) VALUES ('legacy-income', 125000, 'fixed', 1791504000000, 1791504000000)
      ''');
        await database.customStatement(
          'ALTER TABLE incomes DROP COLUMN category_id',
        );
        await database.customStatement(
          "DELETE FROM categories WHERE id = 'income_uncategorized'",
        );
        await database.customStatement(
          'ALTER TABLE categories DROP COLUMN kind',
        );
        await database.customStatement('PRAGMA user_version = 11');
        await database.close();

        database = AppDatabase(NativeDatabase(file));
        final income = await database
            .customSelect(
              "SELECT amount_minor, source, category_id FROM incomes "
              "WHERE id = 'legacy-income'",
            )
            .getSingle();
        final category = await database
            .customSelect(
              "SELECT name, kind FROM categories WHERE id = 'income_uncategorized'",
            )
            .getSingle();
        expect(income.read<int>('amount_minor'), 125000);
        expect(income.read<String>('source'), 'fixed');
        expect(income.read<String>('category_id'), 'income_uncategorized');
        expect(category.read<String>('name'), 'Chưa phân loại');
        expect(category.read<String>('kind'), 'income');
      } finally {
        await database?.close();
        await directory.delete(recursive: true);
      }
    },
  );
}
