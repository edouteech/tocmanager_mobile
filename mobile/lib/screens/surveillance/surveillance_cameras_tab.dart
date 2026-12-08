import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../providers/surveillance_provider.dart';
import '../../theme/app_theme.dart';

class SurveillanceCamerasTab extends StatelessWidget {
  final String? activeMagasinId;

  const SurveillanceCamerasTab({super.key, this.activeMagasinId});

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<SurveillanceProvider>();

    return RefreshIndicator(
      onRefresh: () => provider.loadCameras(magasinId: activeMagasinId),
      child: _buildBody(provider),
    );
  }

  Widget _buildBody(SurveillanceProvider provider) {
    if (provider.isLoadingCameras && provider.cameras.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: AppColors.primary));
    }
    if (provider.cameras.isEmpty) {
      return ListView(
        children: const [
          Padding(
            padding: EdgeInsets.all(32),
            child: Text(
              'Aucune caméra déclarée pour ce magasin.',
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textMedium),
            ),
          ),
        ],
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(12),
      itemCount: provider.cameras.length,
      separatorBuilder: (_, idx) => const SizedBox(height: 10),
      itemBuilder: (context, idx) {
        final cam = provider.cameras[idx];
        final statusColor = cam.isOnline ? AppColors.success : AppColors.warning;

        return Container(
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
                  color: AppColors.primarySurface,
                  borderRadius: BorderRadius.circular(12),
                ),
                child: const Icon(Icons.videocam_rounded, color: AppColors.primary),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      cam.name,
                      style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14, color: AppColors.textDark),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${cam.magasinName ?? 'Magasin'} - Zone ${cam.locationLabel}',
                      style: const TextStyle(fontSize: 12, color: AppColors.textMedium),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'Clé : ${cam.streamKey}',
                      style: const TextStyle(fontSize: 11, color: AppColors.textLight),
                    ),
                  ],
                ),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(
                      color: statusColor.withAlpha(24),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Text(
                      cam.isOnline ? 'En ligne' : 'Hors ligne',
                      style: TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: statusColor),
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    cam.isActive ? 'Corrélation active' : 'En pause',
                    style: const TextStyle(fontSize: 10, color: AppColors.textLight),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}
