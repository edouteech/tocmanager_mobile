import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:tocmanager/database/database_helper.dart';
import 'package:tocmanager/services/sync_service.dart';

void main() {
  setUpAll(() {
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfi;
  });

  setUp(() async {
    final db = await DatabaseHelper.instance.database;
    await db.delete('sync_queue');
  });

  test('quarantined items are counted separately and can be retried or deleted', () async {
    final db = await DatabaseHelper.instance.database;
    final rowId = await db.insert('sync_queue', {
      'entity_type': 'product',
      'entity_uuid': 'prod-q-1',
      'action': 'create',
      'payload': '{}',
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

    await SyncService.instance.retryQuarantinedItem(rowId);
    expect(await SyncService.instance.getQuarantinedQueueCount(), 0);
    expect(await SyncService.instance.getPendingQueueCount(), 1);

    await db.update('sync_queue', {'status': 'quarantined'}, where: 'id = ?', whereArgs: [rowId]);
    await SyncService.instance.deleteQuarantinedItem(rowId);
    expect(await SyncService.instance.getQuarantinedQueueCount(), 0);
    expect(await SyncService.instance.getPendingQueueCount(), 0);
  });
}
