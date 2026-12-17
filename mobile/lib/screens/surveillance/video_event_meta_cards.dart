import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import '../../models/surveillance_models.dart';
import '../../theme/app_theme.dart';

class VideoEventMetaCards extends StatelessWidget {
  final VideoEventModel event;
  final DateFormat dateFmt;

  const VideoEventMetaCards({
    super.key,
    required this.event,
    required this.dateFmt,
  });

  @override
  Widget build(BuildContext context) {
    final conf = event.confidencePercentLabel;
    return Column(
      children: [
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: AppColors.background,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.divider),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _metaRow('Caméra', event.cameraName ?? 'Non attribuée'),
              _metaRow(
                'Période',
                '${dateFmt.format(event.startedAt)} - ${DateFormat('HH:mm:ss').format(event.endedAt)}',
              ),
              _metaRow('Source', event.source),
              if (event.formattedOffsetLabel != null)
                _metaRow('Repère vidéo', event.formattedOffsetLabel!),
              if (event.venteSyncId != null) _metaRow('Vente', event.venteSyncId!),
              if (event.cashSessionId != null) _metaRow('Session caisse', event.cashSessionId!),
              if (event.decaissementSyncId != null) _metaRow('Décaissement', event.decaissementSyncId!),
            ],
          ),
        ),
        if (event.aiSummary != null || conf != null) ...[
          const SizedBox(height: 12),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: AppColors.primarySurface,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: AppColors.primaryLight),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(Icons.auto_awesome, color: AppColors.primary, size: 16),
                    const SizedBox(width: 6),
                    const Text('Analyse IA', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 12)),
                    const Spacer(),
                    if (conf != null)
                      Text(
                        'Confiance $conf',
                        style: const TextStyle(
                          fontSize: 11,
                          fontWeight: FontWeight.w700,
                          color: AppColors.primary,
                        ),
                      ),
                  ],
                ),
                if (event.aiSummary != null) ...[
                  const SizedBox(height: 6),
                  Text(
                    event.aiSummary!,
                    style: const TextStyle(fontSize: 12, color: AppColors.textDark),
                  ),
                ],
              ],
            ),
          ),
        ],
      ],
    );
  }

  Widget _metaRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          SizedBox(
            width: 105,
            child: Text(label, style: const TextStyle(fontSize: 12, color: AppColors.textMedium)),
          ),
          Expanded(
            child: Text(
              value,
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: AppColors.textDark),
            ),
          ),
        ],
      ),
    );
  }
}
