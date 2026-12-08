import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import '../../models/surveillance_models.dart';
import '../../providers/surveillance_provider.dart';
import '../../theme/app_theme.dart';
import 'fullscreen_video_screen.dart';
import 'video_event_detail_sheet.dart';

class SurveillanceAlertsTab extends StatelessWidget {
  final String? activeMagasinId;
  final VideoSurfaceBuilder? videoSurfaceBuilder;

  const SurveillanceAlertsTab({
    super.key,
    this.activeMagasinId,
    this.videoSurfaceBuilder,
  });

  static const _filters = [
    ('', 'Toutes'),
    ('pending', 'En attente'),
    ('confirmed', 'Confirmées'),
    ('false_positive', 'Faux positifs'),
  ];

  Color _statusColor(String status) {
    if (status == 'confirmed') return AppColors.danger;
    if (status == 'false_positive') return AppColors.success;
    return AppColors.warning;
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<SurveillanceProvider>();
    final summary = provider.summary;

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 6),
          child: Row(
            children: [
              _kpiChip('Total', summary.total, AppColors.primary),
              const SizedBox(width: 8),
              _kpiChip('Attente', summary.pending, AppColors.warning),
              const SizedBox(width: 8),
              _kpiChip('Confirmées', summary.confirmed, AppColors.danger),
              const SizedBox(width: 8),
              _kpiChip('Faux pos.', summary.falsePositive, AppColors.success),
            ],
          ),
        ),
        SizedBox(
          height: 44,
          child: ListView.separated(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            itemCount: _filters.length,
            separatorBuilder: (_, idx) => const SizedBox(width: 8),
            itemBuilder: (context, idx) {
              final (value, label) = _filters[idx];
              final selected = provider.selectedReviewStatus == value;
              return ChoiceChip(
                label: Text(label),
                selected: selected,
                onSelected: (_) => provider.setReviewStatusFilter(
                  value,
                  magasinId: activeMagasinId,
                ),
              );
            },
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => provider.loadEvents(magasinId: activeMagasinId),
            child: _buildList(context, provider),
          ),
        ),
      ],
    );
  }

  Widget _kpiChip(String label, int value, Color color) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 6),
        decoration: BoxDecoration(
          color: color.withAlpha(20),
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: color.withAlpha(70)),
        ),
        child: Column(
          children: [
            Text(
              '$value',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: color),
            ),
            Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 10, color: AppColors.textMedium),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildList(BuildContext context, SurveillanceProvider provider) {
    if (provider.isLoadingEvents && provider.events.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: AppColors.primary));
    }
    if (provider.errorMessage != null && provider.events.isEmpty) {
      return ListView(
        children: [
          Padding(
            padding: const EdgeInsets.all(24),
            child: Text(
              provider.errorMessage!,
              textAlign: TextAlign.center,
              style: const TextStyle(color: AppColors.danger),
            ),
          ),
        ],
      );
    }
    if (provider.events.isEmpty) {
      return ListView(
        children: const [
          Padding(
            padding: EdgeInsets.all(32),
            child: Text(
              'Aucune alerte vidéo trouvée.',
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textMedium),
            ),
          ),
        ],
      );
    }

    final fmt = DateFormat('dd/MM HH:mm');
    return ListView.separated(
      padding: const EdgeInsets.all(12),
      itemCount: provider.events.length,
      separatorBuilder: (_, idx) => const SizedBox(height: 10),
      itemBuilder: (context, idx) {
        final ev = provider.events[idx];
        return _eventCard(context, ev, fmt);
      },
    );
  }

  Widget _eventCard(BuildContext context, VideoEventModel ev, DateFormat fmt) {
    final badgeColor = _statusColor(ev.reviewStatus);
    return InkWell(
      borderRadius: BorderRadius.circular(14),
      onTap: () => VideoEventDetailSheet.show(
        context,
        initialEvent: ev,
        videoSurfaceBuilder: videoSurfaceBuilder,
      ),
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.divider),
        ),
        child: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: badgeColor.withAlpha(24),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Icon(Icons.videocam_outlined, color: badgeColor),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    ev.eventTypeLabel,
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14, color: AppColors.textDark),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    '${ev.cameraName ?? 'Caméra'} - ${fmt.format(ev.createdAt)}',
                    style: const TextStyle(fontSize: 12, color: AppColors.textMedium),
                  ),
                  if (ev.aiSummary != null) ...[
                    const SizedBox(height: 4),
                    Text(
                      ev.aiSummary!,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(fontSize: 11, color: AppColors.textLight),
                    ),
                  ],
                ],
              ),
            ),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
              decoration: BoxDecoration(
                color: badgeColor.withAlpha(26),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(
                ev.reviewStatusLabel,
                style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: badgeColor),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
