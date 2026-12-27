import 'dart:convert';
import 'dart:io';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:path/path.dart' as p;
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:tocmanager/database/database_helper.dart';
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
    tempDir = await Directory.systemTemp.createTemp('toc083_test_');
    await DatabaseHelper.resetForTesting(
      dbPath: p.join(tempDir.path, 'toc083.db'),
    );
  });

  tearDown(() async {
    await DatabaseHelper.resetForTesting();
    if (await tempDir.exists()) {
      await tempDir.delete(recursive: true);
    }
  });

  test('deferred category dependency does not increment attempts or quarantine', () async {
    final db = await DatabaseHelper.instance.database;
    final now = DateTime.now().toUtc().toIso8601String();
    const prodId = 'prod-deferred-1';
    const catId = 'cat-failed-1';

    await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': prodId,
      'action': 'create',
      'payload': jsonEncode({'sync_id': prodId, 'name': 'Produit Dep', 'category_sync_id': catId}),
      'created_at': now,
      'attempts': 4,
      'status': 'pending',
    });

    await SyncService.instance.pushPendingQueueWithPost((body) async {
      return http.Response(
        jsonEncode({
          'synced_count': 0,
          'rejected_count': 1,
          'synced_uuids': [],
          'errors': ['Product $prodId: DEFERRED_CATEGORY_DEPENDENCY ($catId)'],
        }),
        200,
      );
    });

    final rowsAfterDefer = await db.query('sync_queue');
    expect(rowsAfterDefer.length, 1);
    expect(rowsAfterDefer.single['status'], 'pending');
    expect(rowsAfterDefer.single['attempts'], 4);
    expect(rowsAfterDefer.single['last_error'], contains('DEFERRED_CATEGORY_DEPENDENCY'));

    await SyncService.instance.pushPendingQueueWithPost((body) async {
      return http.Response(
        jsonEncode({
          'synced_count': 1,
          'rejected_count': 0,
          'synced_uuids': [prodId],
          'errors': [],
        }),
        200,
      );
    });

    expect(await SyncService.instance.getPendingQueueCount(), 0);
    expect(await SyncService.instance.getQuarantinedQueueCount(), 0);
  });

  test('mixed batch matches errors per entity uuid', () async {
    final db = await DatabaseHelper.instance.database;
    final now = DateTime.now().toUtc().toIso8601String();
    const badId = 'prod-bad-1';
    const depId = 'prod-dep-2';
    const catId = 'cat-failed-2';

    await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': badId,
      'action': 'create',
      'payload': jsonEncode({'sync_id': badId, 'name': 'Bad'}),
      'created_at': now,
      'attempts': 4,
      'status': 'pending',
    });
    await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': depId,
      'action': 'create',
      'payload': jsonEncode({'sync_id': depId, 'name': 'Dep', 'category_sync_id': catId}),
      'created_at': now,
      'attempts': 4,
      'status': 'pending',
    });

    await SyncService.instance.pushPendingQueueWithPost((body) async {
      return http.Response(
        jsonEncode({
          'synced_count': 0,
          'rejected_count': 2,
          'synced_uuids': [],
          'errors': [
            'Product $badId: validation failed',
            'Product $depId: DEFERRED_CATEGORY_DEPENDENCY ($catId)',
          ],
        }),
        200,
      );
    });

    final badRow = (await db.query('sync_queue', where: 'entity_uuid = ?', whereArgs: [badId])).single;
    final depRow = (await db.query('sync_queue', where: 'entity_uuid = ?', whereArgs: [depId])).single;

    expect(badRow['status'], 'quarantined');
    expect(badRow['attempts'], 5);
    expect(badRow['last_error'], 'Product $badId: validation failed');

    expect(depRow['status'], 'pending');
    expect(depRow['attempts'], 4);
    expect(depRow['last_error'], 'Product $depId: DEFERRED_CATEGORY_DEPENDENCY ($catId)');
  });
}
