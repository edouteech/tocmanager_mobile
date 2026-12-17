import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:video_player/video_player.dart';
import '../../models/surveillance_models.dart';
import '../../providers/surveillance_provider.dart';
import '../../theme/app_theme.dart';
import 'fullscreen_video_screen.dart';

class ClipVideoPlayerWidget extends StatefulWidget {
  final VideoEventModel event;
  final VideoSurfaceBuilder? videoSurfaceBuilder;
  final VoidCallback? onRefresh;

  const ClipVideoPlayerWidget({
    super.key,
    required this.event,
    this.videoSurfaceBuilder,
    this.onRefresh,
  });

  @override
  State<ClipVideoPlayerWidget> createState() => _ClipVideoPlayerWidgetState();
}

class _ClipVideoPlayerWidgetState extends State<ClipVideoPlayerWidget> {
  Uri? _playbackUri;
  VideoPlayerController? _controller;
  double? _seekOffsetSeconds;
  bool _isLoading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    if (widget.event.isClipReady) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _loadClip());
    }
  }

  @override
  void didUpdateWidget(covariant ClipVideoPlayerWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.event.id != widget.event.id ||
        (!oldWidget.event.isClipReady && widget.event.isClipReady)) {
      _disposeController();
      if (widget.event.isClipReady) {
        WidgetsBinding.instance.addPostFrameCallback((_) => _loadClip());
      }
    }
  }

  @override
  void dispose() {
    _disposeController();
    super.dispose();
  }

  void _disposeController() {
    _controller?.dispose();
    _controller = null;
    _playbackUri = null;
    _seekOffsetSeconds = null;
    _error = null;
  }

  Future<void> _loadClip() async {
    if (!mounted || !widget.event.isClipReady) return;
    setState(() {
      _isLoading = true;
      _error = null;
    });

    try {
      final token =
          await context.read<SurveillanceProvider>().requestClipToken(widget.event.id);
      if (!mounted) return;

      _playbackUri = token.playbackUri;
      final effectiveOffset = token.seekOffsetSeconds ?? widget.event.alertOffsetSeconds;
      _seekOffsetSeconds = effectiveOffset;
      if (widget.videoSurfaceBuilder == null) {
        final ctrl = VideoPlayerController.networkUrl(token.playbackUri);
        await ctrl.initialize();
        if (!mounted) {
          await ctrl.dispose();
          return;
        }
        if (effectiveOffset != null && effectiveOffset > 0) {
          await _seekToOffset(ctrl, effectiveOffset);
        }
        _controller = ctrl;
      }

      setState(() => _isLoading = false);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isLoading = false;
        _error = e.toString();
      });
    }
  }

  Future<void> _seekToOffset(VideoPlayerController ctrl, double offsetSeconds) =>
      ctrl.seekTo(Duration(milliseconds: (offsetSeconds * 1000).round()));

  void _openFullscreen() {
    final uri = _playbackUri;
    if (uri == null) return;
    Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => FullscreenVideoScreen(
          title: widget.event.cameraName ?? widget.event.eventTypeLabel,
          subtitle: widget.event.magasinName,
          playbackUri: uri,
          controller: _controller,
          videoSurfaceBuilder: widget.videoSurfaceBuilder,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.event.isClipReady) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: AppColors.primarySurface,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.divider),
        ),
        child: Column(
          children: [
            Icon(
              widget.event.clipStatus == 'uploading' ? Icons.cloud_upload_outlined : Icons.hourglass_top_rounded,
              color: AppColors.primary,
              size: 32,
            ),
            const SizedBox(height: 8),
            const Text('Clip vidéo indisponible pour le moment', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 13, color: AppColors.textDark)),
            const SizedBox(height: 4),
            Text(widget.event.clipStatusLabel, textAlign: TextAlign.center, style: const TextStyle(fontSize: 12, color: AppColors.textMedium)),
            if (widget.onRefresh != null) ...[
              const SizedBox(height: 10),
              OutlinedButton.icon(onPressed: widget.onRefresh, icon: const Icon(Icons.refresh_rounded, size: 16), label: const Text('Actualiser')),
            ],
          ],
        ),
      );
    }

    if (_isLoading) {
      return Container(
        height: 190,
        decoration: BoxDecoration(color: const Color(0xFF0F172A), borderRadius: BorderRadius.circular(14)),
        child: const Center(child: CircularProgressIndicator(color: AppColors.primary)),
      );
    }
    if (_error != null || _playbackUri == null) {
      return Container(
        width: double.infinity,
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(color: const Color(0xFF0F172A), borderRadius: BorderRadius.circular(14)),
        child: Column(
          children: [
            const Icon(Icons.error_outline, color: AppColors.danger, size: 32),
            const SizedBox(height: 8),
            Text(_error ?? 'Impossible de charger le clip vidéo.', textAlign: TextAlign.center, style: const TextStyle(color: Colors.white70, fontSize: 12)),
            const SizedBox(height: 10),
            TextButton.icon(onPressed: _loadClip, icon: const Icon(Icons.refresh_rounded, color: AppColors.primary), label: const Text('Réessayer', style: TextStyle(color: Colors.white))),
          ],
        ),
      );
    }

    return ClipRRect(
      borderRadius: BorderRadius.circular(14),
      child: Container(
        color: Colors.black,
        child: Column(
          children: [
            AspectRatio(
              aspectRatio: 16 / 9,
              child: widget.videoSurfaceBuilder != null
                  ? widget.videoSurfaceBuilder!(context, _playbackUri!, false)
                  : (_controller != null && _controller!.value.isInitialized
                      ? VideoPlayer(_controller!)
                      : const SizedBox.shrink()),
            ),
            Container(
              color: const Color(0xFF0F172A),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
              child: Row(
                children: [
                  if (_controller != null)
                    IconButton(
                      onPressed: () {
                        setState(() {
                          if (_controller!.value.isPlaying) {
                            _controller!.pause();
                          } else {
                            _controller!.play();
                          }
                        });
                      },
                      icon: Icon(
                        _controller!.value.isPlaying ? Icons.pause_rounded : Icons.play_arrow_rounded,
                        color: Colors.white,
                      ),
                    ),
                  const Spacer(),
                  if (_controller != null && _seekOffsetSeconds != null && _seekOffsetSeconds! > 0)
                    TextButton.icon(
                      onPressed: () => _seekToOffset(_controller!, _seekOffsetSeconds!),
                      icon: const Icon(Icons.my_location_rounded, color: AppColors.primary, size: 16),
                      label: Text(widget.event.formattedOffsetLabel ?? 'Repère', style: const TextStyle(color: Colors.white, fontSize: 11)),
                    ),
                  TextButton.icon(
                    onPressed: _openFullscreen,
                    icon: const Icon(Icons.fullscreen_rounded, color: AppColors.primary, size: 18),
                    label: const Text('Plein écran', style: TextStyle(color: Colors.white, fontSize: 12)),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
