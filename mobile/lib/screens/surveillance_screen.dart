import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/auth_provider.dart';
import '../providers/surveillance_provider.dart';
import '../providers/tenant_provider.dart';
import '../theme/app_theme.dart';
import 'surveillance/fullscreen_video_screen.dart';
import 'surveillance/surveillance_alerts_tab.dart';
import 'surveillance/surveillance_cameras_tab.dart';
import 'surveillance/surveillance_live_tab.dart';

class SurveillanceScreen extends StatefulWidget {
  final VideoSurfaceBuilder? videoSurfaceBuilder;

  const SurveillanceScreen({super.key, this.videoSurfaceBuilder});

  @override
  State<SurveillanceScreen> createState() => _SurveillanceScreenState();
}

class _SurveillanceScreenState extends State<SurveillanceScreen> {
  String? _loadedScopeKey;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final user = context.read<AuthProvider>().currentUser;
    if (user == null || !user.canViewSurveillance) return;

    final tenant = context.read<TenantProvider>();
    final activeMagasinId = tenant.isConsolidatedMode ? null : tenant.currentMagasin?.id;
    final nextScopeKey = '${tenant.currentBoutique?.id ?? ''}:${activeMagasinId ?? 'all'}';

    if (_loadedScopeKey != nextScopeKey) {
      _loadedScopeKey = nextScopeKey;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        context.read<SurveillanceProvider>().loadAll(magasinId: activeMagasinId);
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final user = context.watch<AuthProvider>().currentUser;
    if (user == null || !user.canViewSurveillance) {
      return Scaffold(
        appBar: AppBar(title: const Text('Accès restreint')),
        body: Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.videocam_off_outlined, color: AppColors.danger, size: 56),
                const SizedBox(height: 12),
                const Text(
                  'Accès Réservé aux Responsables',
                  style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: AppColors.textDark),
                ),
                const SizedBox(height: 6),
                const Text(
                  'La vidéosurveillance est réservée aux gérants et administrateurs autorisés.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 13, color: AppColors.textMedium),
                ),
                const SizedBox(height: 16),
                ElevatedButton(
                  onPressed: () => Navigator.of(context).pop(),
                  child: const Text('Retour'),
                ),
              ],
            ),
          ),
        ),
      );
    }

    final canViewLive = user.canViewSurveillanceLive;
    final tenant = context.watch<TenantProvider>();
    final activeMagasinId = tenant.isConsolidatedMode ? null : tenant.currentMagasin?.id;

    return DefaultTabController(
      length: canViewLive ? 3 : 2,
      child: Scaffold(
        backgroundColor: AppColors.background,
        appBar: AppBar(
          title: const Text('Vidéosurveillance'),
          actions: [
            IconButton(
              icon: const Icon(Icons.refresh_rounded),
              tooltip: 'Actualiser',
              onPressed: () =>
                  context.read<SurveillanceProvider>().loadAll(magasinId: activeMagasinId),
            ),
          ],
          bottom: TabBar(
            labelColor: AppColors.primary,
            unselectedLabelColor: AppColors.textMedium,
            indicatorColor: AppColors.primary,
            tabs: [
              const Tab(text: 'Alertes'),
              const Tab(text: 'Caméras'),
              if (canViewLive) const Tab(text: 'Direct'),
            ],
          ),
        ),
        body: TabBarView(
          children: [
            SurveillanceAlertsTab(
              activeMagasinId: activeMagasinId,
              videoSurfaceBuilder: widget.videoSurfaceBuilder,
            ),
            SurveillanceCamerasTab(activeMagasinId: activeMagasinId),
            if (canViewLive)
              SurveillanceLiveTab(
                activeMagasinId: activeMagasinId,
                videoSurfaceBuilder: widget.videoSurfaceBuilder,
              ),
          ],
        ),
      ),
    );
  }
}
