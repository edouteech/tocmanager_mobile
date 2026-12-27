import 'dart:convert';
import 'dart:io';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as p;
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:tocmanager/database/database_helper.dart';
import 'package:tocmanager/services/network_service.dart';
import 'package:tocmanager/services/sync_service.dart';

void main() {
  late Directory tempDir;

  setUpAll(() {
    TestWidgetsFlutterBinding.ensureInitialized();
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfi;
  });

  setUp(() async {
    FlutterSecureStorage.setMockInitialValues({});
    NetworkService.instance.setOnlineForTesting(false);
    tempDir = await Directory.systemTemp.createTemp('toc082_test_');
    await DatabaseHelper.resetForTesting(
      dbPath: p.join(tempDir.path, 'toc082.db'),
    );
  });

  tearDown(() async {
    await DatabaseHelper.resetForTesting();
    if (await tempDir.exists()) {
      await tempDir.delete(recursive: true);
    }
  });

  test('quarantined item is counted separately from pending queue', () async {
    final db = await DatabaseHelper.instance.database;
    await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': 'prod-q-1',
      'action': 'create',
      'payload': jsonEncode({'sync_id': 'prod-q-1', 'name': 'Produit Q'}),
      'created_at': DateTime.now().toUtc().toIso8601String(),
      'attempts': 5,
      'status': 'quarantined',
      'last_error': 'HTTP 422',
    });

    expect(await SyncService.instance.getPendingQueueCount(), 0);
    expect(await SyncService.instance.getQuarantinedQueueCount(), 1);

    final items = await SyncService.instance.getQuarantinedItems();
    expect(items.length, 1);
    expect(items.first['last_error'], 'HTTP 422');
  });

  test('retryQuarantinedItem resets item to pending and pushPendingQueue drains it', () async {
    final db = await DatabaseHelper.instance.database;
    final rowId = await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': 'prod-q-1',
      'action': 'create',
      'payload': jsonEncode({'sync_id': 'prod-q-1', 'name': 'Produit Q'}),
      'created_at': DateTime.now().toUtc().toIso8601String(),
      'attempts': 5,
      'status': 'quarantined',
      'last_error': 'HTTP 422',
    });

    await SyncService.instance.retryQuarantinedItem(rowId);

    expect(await SyncService.instance.getQuarantinedQueueCount(), 0);
    expect(await SyncService.instance.getPendingQueueCount(), 1);

    final row = (await db.query('sync_queue', where: 'id = ?', whereArgs: [rowId])).single;
    expect(row['status'], 'pending');
    expect(row['attempts'], 0);
    expect(row['last_error'], isNull);

    final pushedIds = <String>[];
    await SyncService.instance.pushPendingQueueWithPost((body) async {
      final prods = (body['products'] as List).cast<Map<String, dynamic>>();
      for (final prod in prods) {
        pushedIds.add(prod['sync_id'].toString());
      }
      return http.Response(
        jsonEncode({
          'synced_count': pushedIds.length,
          'rejected_count': 0,
          'synced_uuids': pushedIds,
          'errors': [],
        }),
        200,
      );
    });

    expect(pushedIds, ['prod-q-1']);
    expect(await SyncService.instance.getPendingQueueCount(), 0);
    expect(await SyncService.instance.getQuarantinedQueueCount(), 0);
  });

  test('retryAllQuarantined resets multiple rows and delete removes only target row', () async {
    final db = await DatabaseHelper.instance.database;
    final now = DateTime.now().toUtc().toIso8601String();
    final q1 = await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': 'prod-q-a',
      'action': 'create',
      'payload': jsonEncode({'sync_id': 'prod-q-a', 'name': 'A'}),
      'created_at': now,
      'attempts': 5,
      'status': 'quarantined',
      'last_error': 'err a',
    });
    final q2 = await db.insert('sync_queue', {
      'entity_type': 'category',
      'entity_uuid': 'cat-q-b',
      'action': 'create',
      'payload': jsonEncode({'sync_id': 'cat-q-b', 'name': 'B'}),
      'created_at': now,
      'attempts': 5,
      'status': 'quarantined',
      'last_error': 'err b',
    });
    await db.insert('sync_queue', {
      'entity_type': 'client',
      'entity_uuid': 'cl-pending',
      'action': 'create',
      'payload': jsonEncode({'sync_id': 'cl-pending', 'name': 'Keep'}),
      'created_at': now,
      'attempts': 0,
      'status': 'pending',
    });

    await SyncService.instance.retryAllQuarantined();
    expect(await SyncService.instance.getQuarantinedQueueCount(), 0);
    expect(await SyncService.instance.getPendingQueueCount(), 3);

    await db.update('sync_queue', {'status': 'quarantined'}, where: 'id = ?', whereArgs: [q1]);
    await SyncService.instance.deleteQuarantinedItem(q1);

    final remaining = await db.query('sync_queue', orderBy: 'id ASC');
    expect(remaining.map((r) => r['id']).toList(), containsAll([q2]));
    expect(remaining.any((r) => r['id'] == q1), isFalse);
    expect(remaining.any((r) => r['entity_uuid'] == 'cl-pending'), isTrue);
  });
}
