import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/sync_provider.dart';
import '../services/sync_service.dart';
import '../theme/app_theme.dart';

class SyncQuarantineSheet extends StatefulWidget {
  const SyncQuarantineSheet({super.key});

  static Future<void> show(BuildContext context) {
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => const SyncQuarantineSheet(),
    );
  }

  @override
  State<SyncQuarantineSheet> createState() => _SyncQuarantineSheetState();
}

class _SyncQuarantineSheetState extends State<SyncQuarantineSheet> {
  List<Map<String, dynamic>> _items = const [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final rows = await SyncService.instance.getQuarantinedItems();
    if (mounted) {
      setState(() {
        _items = rows;
        _loading = false;
      });
    }
  }

  Future<void> _retryOne(int id) async {
    await context.read<SyncProvider>().retryQuarantinedItem(id);
    await _load();
  }

  Future<void> _deleteOne(int id) async {
    await context.read<SyncProvider>().deleteQuarantinedItem(id);
    await _load();
  }

  Future<void> _retryAll() async {
    await context.read<SyncProvider>().retryAllQuarantined();
    await _load();
  }

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                const Icon(Icons.report_problem_outlined, color: AppColors.danger),
                const SizedBox(width: 10),
                const Expanded(
                  child: Text(
                    'Éléments bloqués (quarantaine)',
                    style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold, color: AppColors.textDark),
                  ),
                ),
                if (_items.isNotEmpty)
                  TextButton(
                    key: const Key('quarantine_retry_all'),
                    onPressed: _retryAll,
                    child: const Text('Tout réessayer'),
                  ),
              ],
            ),
            const SizedBox(height: 12),
            if (_loading)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_items.isEmpty)
              const Padding(
                padding: EdgeInsets.all(20),
                child: Text(
                  'Aucun élément bloqué dans la file de synchronisation.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: AppColors.textMedium, fontSize: 13),
                ),
              )
            else
              ConstrainedBox(
                constraints: const BoxConstraints(maxHeight: 320),
                child: ListView.separated(
                  shrinkWrap: true,
                  itemCount: _items.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 8),
                  itemBuilder: (_, idx) {
                    final item = _items[idx];
                    final rowId = item['id'] as int;
                    final type = (item['entity_type'] as String?) ?? 'element';
                    final err = (item['last_error'] as String?) ?? 'Rejeté par le serveur';
                    return Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: AppColors.dangerLight,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: AppColors.danger.withAlpha(50)),
                      ),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  type.toUpperCase(),
                                  style: const TextStyle(fontSize: 11, fontWeight: FontWeight.bold, color: AppColors.danger),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  err,
                                  style: const TextStyle(fontSize: 12, color: AppColors.textDark),
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ],
                            ),
                          ),
                          IconButton(
                            key: Key('quarantine_retry_$rowId'),
                            tooltip: 'Réessayer',
                            icon: const Icon(Icons.refresh, color: AppColors.primary),
                            onPressed: () => _retryOne(rowId),
                          ),
                          IconButton(
                            key: Key('quarantine_delete_$rowId'),
                            tooltip: 'Supprimer',
                            icon: const Icon(Icons.delete_outline, color: AppColors.danger),
                            onPressed: () => _deleteOne(rowId),
                          ),
                        ],
                      ),
                    );
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }
}
