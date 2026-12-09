import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../../models/surveillance_models.dart';
import '../../providers/surveillance_provider.dart';
import '../../theme/app_theme.dart';
import '../../widgets/app_toast.dart';
import 'fullscreen_video_screen.dart';

class SurveillanceLiveTab extends StatefulWidget {
  final String? activeMagasinId;
  final VideoSurfaceBuilder? videoSurfaceBuilder;

  const SurveillanceLiveTab({
    super.key,
    this.activeMagasinId,
    this.videoSurfaceBuilder,
  });

  @override
  State<SurveillanceLiveTab> createState() => _SurveillanceLiveTabState();
}

class _SurveillanceLiveTabState extends State<SurveillanceLiveTab> {
  String? _requestingCamId;

  Future<void> _openLiveFullscreen(SurveillanceCamera cam) async {
    if (_requestingCamId != null) return;
    setState(() => _requestingCamId = cam.id);
    try {
      final token = await context.read<SurveillanceProvider>().requestLiveToken(cam.id);
      if (!mounted) return;
      if (!token.liveConfigured || token.hlsUri == null) {
        AppToast.showWarning(
          context,
          'Relais Direct HLS MediaMTX non configuré sur le serveur.',
        );
        return;
      }
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => FullscreenVideoScreen(
            title: cam.name,
            subtitle: '${cam.magasinName ?? 'Magasin'} - ${cam.locationLabel}',
            playbackUri: token.hlsUri,
            videoSurfaceBuilder: widget.videoSurfaceBuilder,
          ),
        ),
      );
    } catch (e) {
      if (!mounted) return;
      AppToast.showError(context, e.toString());
    } finally {
      if (mounted) {
        setState(() => _requestingCamId = null);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<SurveillanceProvider>();

    if (provider.isLoadingCameras && provider.cameras.isEmpty) {
      return const Center(child: CircularProgressIndicator(color: AppColors.primary));
    }

    if (provider.cameras.isEmpty) {
      return const Center(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Text(
            'Aucune caméra configurée pour le visionnage en direct.',
            textAlign: TextAlign.center,
            style: TextStyle(color: AppColors.textMedium),
          ),
        ),
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(12),
      itemCount: provider.cameras.length,
      separatorBuilder: (_, idx) => const SizedBox(height: 12),
      itemBuilder: (context, idx) {
        final cam = provider.cameras[idx];
        final isLoadingThis = _requestingCamId == cam.id;
        return Container(
          decoration: BoxDecoration(
            color: const Color(0xFF0F172A),
            borderRadius: BorderRadius.circular(16),
          ),
          clipBehavior: Clip.antiAlias,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AspectRatio(
                aspectRatio: 16 / 9,
                child: Container(
                  color: const Color(0xFF0B1120),
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Icon(
                        cam.isOnline ? Icons.sensors_rounded : Icons.videocam_off_outlined,
                        color: cam.isOnline ? AppColors.primary : Colors.white54,
                        size: 36,
                      ),
                      const SizedBox(height: 8),
                      Text(
                        cam.isOnline
                            ? 'Flux direct prêt (WebRTC / MediaMTX)'
                            : 'Boîtier local hors ligne : flux direct en attente',
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: Colors.white70, fontSize: 12),
                      ),
                    ],
                  ),
                ),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            cam.name,
                            style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 13),
                          ),
                          Text(
                            '${cam.magasinName ?? 'Magasin'} - ${cam.locationLabel}',
                            style: const TextStyle(color: Colors.white60, fontSize: 11),
                          ),
                        ],
                      ),
                    ),
                    TextButton.icon(
                      onPressed: isLoadingThis ? null : () => _openLiveFullscreen(cam),
                      icon: isLoadingThis
                          ? const SizedBox(
                              width: 14,
                              height: 14,
                              child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.primary),
                            )
                          : const Icon(Icons.fullscreen_rounded, color: AppColors.primary, size: 18),
                      label: const Text('Plein écran', style: TextStyle(color: Colors.white, fontSize: 12)),
                    ),
                  ],
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
