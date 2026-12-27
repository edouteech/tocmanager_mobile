import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/sync_provider.dart';
import '../services/sync_service.dart';
import '../theme/app_theme.dart';
import 'sync_status_sheet.dart';

class SyncStatusBadge extends StatelessWidget {
  const SyncStatusBadge({super.key});

  Widget _buildBaseIcon(SyncStatus status) {
    switch (status) {
      case SyncStatus.syncing:
        return const SizedBox(
          width: 18,
          height: 18,
          child: CircularProgressIndicator(
            strokeWidth: 2,
            valueColor: AlwaysStoppedAnimation<Color>(AppColors.warning),
          ),
        );
      case SyncStatus.synced:
        return const Icon(
          Icons.cloud_done_outlined,
          color: AppColors.success,
          size: 22,
        );
      case SyncStatus.offline:
        return const Icon(
          Icons.cloud_off_outlined,
          color: AppColors.textMedium,
          size: 22,
        );
      case SyncStatus.error:
        return const Icon(
          Icons.cloud_off_outlined,
          color: AppColors.danger,
          size: 22,
        );
      case SyncStatus.idle:
        return const Icon(
          Icons.cloud_queue_outlined,
          color: AppColors.textLight,
          size: 22,
        );
    }
  }

  Widget _buildPill({Key? key, required Color color, required String label}) {
    return Positioned(
      top: -4,
      right: -6,
      child: Container(
        key: key,
        padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 1),
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(
          label,
          style: const TextStyle(
            color: Colors.white,
            fontSize: 9,
            fontWeight: FontWeight.bold,
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final sync = context.watch<SyncProvider>();
    final baseIcon = _buildBaseIcon(sync.status);

    Widget? overlayPill;
    if (sync.quarantinedCount > 0) {
      final label = sync.quarantinedCount > 99 ? '99+' : '${sync.quarantinedCount}';
      overlayPill = _buildPill(
        key: const Key('sync_quarantine_badge'),
        color: AppColors.danger,
        label: label,
      );
    } else if (sync.status == SyncStatus.offline && sync.pendingCount > 0) {
      overlayPill = _buildPill(
        color: AppColors.warning,
        label: '${sync.pendingCount}',
      );
    }

    return IconButton(
      tooltip: 'Statut de Synchronisation',
      onPressed: () => SyncStatusSheet.show(context),
      icon: Stack(
        clipBehavior: Clip.none,
        children: [
          baseIcon,
          if (overlayPill != null) overlayPill,
        ],
      ),
    );
  }
}
