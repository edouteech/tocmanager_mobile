import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:video_player/video_player.dart';
import '../../theme/app_theme.dart';

typedef VideoSurfaceBuilder = Widget Function(
  BuildContext context,
  Uri playbackUri,
  bool isFullscreen,
);

class FullscreenVideoScreen extends StatefulWidget {
  final String title;
  final String? subtitle;
  final Uri? playbackUri;
  final VideoPlayerController? controller;
  final VideoSurfaceBuilder? videoSurfaceBuilder;

  const FullscreenVideoScreen({
    super.key,
    required this.title,
    this.subtitle,
    this.playbackUri,
    this.controller,
    this.videoSurfaceBuilder,
  });

  @override
  State<FullscreenVideoScreen> createState() => _FullscreenVideoScreenState();
}

class _FullscreenVideoScreenState extends State<FullscreenVideoScreen> {
  bool _preferLandscape = true;

  @override
  void initState() {
    super.initState();
    _applyOrientation(_preferLandscape);
  }

  @override
  void dispose() {
    SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
    SystemChrome.setPreferredOrientations(const [
      DeviceOrientation.portraitUp,
      DeviceOrientation.portraitDown,
      DeviceOrientation.landscapeLeft,
      DeviceOrientation.landscapeRight,
    ]);
    super.dispose();
  }

  Future<void> _applyOrientation(bool landscape) async {
    if (landscape) {
      await SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky);
      await SystemChrome.setPreferredOrientations(const [
        DeviceOrientation.landscapeLeft,
        DeviceOrientation.landscapeRight,
      ]);
    } else {
      await SystemChrome.setEnabledSystemUIMode(SystemUiMode.edgeToEdge);
      await SystemChrome.setPreferredOrientations(const [
        DeviceOrientation.portraitUp,
        DeviceOrientation.portraitDown,
      ]);
    }
  }

  void _toggleOrientation(Orientation current) {
    final nextLandscape = current != Orientation.landscape;
    setState(() => _preferLandscape = nextLandscape);
    _applyOrientation(nextLandscape);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      body: SafeArea(
        child: OrientationBuilder(
          builder: (context, orientation) {
            final isLandscape = orientation == Orientation.landscape;
            return Stack(
              children: [
                Center(child: _buildVideoContent()),
                Positioned(
                  top: 8,
                  left: 12,
                  right: 12,
                  child: Row(
                    children: [
                      IconButton(
                        onPressed: () => Navigator.of(context).pop(),
                        icon: const Icon(Icons.close_rounded, color: Colors.white),
                        tooltip: 'Fermer plein écran',
                      ),
                      const SizedBox(width: 4),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              widget.title,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            if (widget.subtitle != null)
                              Text(
                                widget.subtitle!,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(color: Colors.white70, fontSize: 11),
                              ),
                          ],
                        ),
                      ),
                      TextButton.icon(
                        onPressed: () => _toggleOrientation(orientation),
                        icon: Icon(
                          isLandscape
                              ? Icons.stay_current_portrait_rounded
                              : Icons.stay_current_landscape_rounded,
                          color: AppColors.primary,
                          size: 18,
                        ),
                        label: Text(
                          isLandscape ? 'Mode Portrait' : 'Mode Paysage',
                          style: const TextStyle(color: Colors.white, fontSize: 12),
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _buildVideoContent() {
    final uri = widget.playbackUri;
    if (uri != null && widget.videoSurfaceBuilder != null) {
      return widget.videoSurfaceBuilder!(context, uri, true);
    }
    final ctrl = widget.controller;
    if (ctrl != null && ctrl.value.isInitialized) {
      return AspectRatio(
        aspectRatio: ctrl.value.aspectRatio > 0 ? ctrl.value.aspectRatio : 16 / 9,
        child: Stack(
          alignment: Alignment.bottomCenter,
          children: [
            VideoPlayer(ctrl),
            VideoProgressIndicator(ctrl, allowScrubbing: true),
          ],
        ),
      );
    }
    return Container(
      margin: const EdgeInsets.all(24),
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: const Color(0xFF0F172A),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white12),
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.videocam_rounded, color: AppColors.primary, size: 42),
          const SizedBox(height: 10),
          Text(
            uri != null
                ? 'Flux vidéo prêt'
                : 'Flux direct en attente du relais MediaMTX du boîtier local.',
            textAlign: TextAlign.center,
            style: const TextStyle(color: Colors.white, fontSize: 13),
          ),
        ],
      ),
    );
  }
}
