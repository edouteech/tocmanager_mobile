import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import '../../models/surveillance_models.dart';
import '../../providers/surveillance_provider.dart';
import '../../theme/app_theme.dart';
import '../../widgets/app_toast.dart';
import 'clip_video_player_widget.dart';
import 'fullscreen_video_screen.dart';
import 'video_event_meta_cards.dart';

class VideoEventDetailSheet extends StatefulWidget {
  final VideoEventModel initialEvent;
  final VideoSurfaceBuilder? videoSurfaceBuilder;

  const VideoEventDetailSheet({
    super.key,
    required this.initialEvent,
    this.videoSurfaceBuilder,
  });

  static Future<void> show(
    BuildContext context, {
    required VideoEventModel initialEvent,
    VideoSurfaceBuilder? videoSurfaceBuilder,
  }) {
    return showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => VideoEventDetailSheet(
        initialEvent: initialEvent,
        videoSurfaceBuilder: videoSurfaceBuilder,
      ),
    );
  }

  @override
  State<VideoEventDetailSheet> createState() => _VideoEventDetailSheetState();
}

class _VideoEventDetailSheetState extends State<VideoEventDetailSheet> {
  late VideoEventModel _event;
  late TextEditingController _notesController;

  @override
  void initState() {
    super.initState();
    _event = widget.initialEvent;
    _notesController = TextEditingController(text: _event.reviewNotes ?? '');
  }

  @override
  void dispose() {
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _submitDecision(String decision) async {
    final provider = context.read<SurveillanceProvider>();
    final updated = await provider.reviewEvent(
      eventId: _event.id,
      decision: decision,
      reviewNotes: _notesController.text,
    );
    if (!mounted) return;
    if (updated != null) {
      setState(() => _event = updated);
      AppToast.showSuccess(context, 'Décision enregistrée.');
    } else {
      AppToast.showError(context, provider.errorMessage ?? 'Échec de la mise à jour.');
    }
  }

  Color _statusColor(String status) {
    if (status == 'confirmed') return AppColors.danger;
    if (status == 'false_positive') return AppColors.success;
    return AppColors.warning;
  }

  @override
  Widget build(BuildContext context) {
    final isSubmitting = context.watch<SurveillanceProvider>().isSubmittingReview;
    final dateFmt = DateFormat('dd/MM/yyyy HH:mm');

    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.88,
      minChildSize: 0.55,
      maxChildSize: 0.96,
      builder: (context, scrollController) => Padding(
        padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
        child: ListView(
          controller: scrollController,
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 24),
          children: [
            Center(
              child: Container(
                width: 42,
                height: 4,
                decoration: BoxDecoration(
                  color: AppColors.divider,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: Text(
                    _event.eventTypeLabel,
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w800, color: AppColors.textDark),
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: _statusColor(_event.reviewStatus).withAlpha(30),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Text(
                    _event.reviewStatusLabel,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: _statusColor(_event.reviewStatus),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 4),
            Text(
              '${_event.magasinName ?? 'Magasin'} - ${dateFmt.format(_event.createdAt)}',
              style: const TextStyle(fontSize: 12, color: AppColors.textMedium),
            ),
            const SizedBox(height: 14),
            ClipVideoPlayerWidget(
              event: _event,
              videoSurfaceBuilder: widget.videoSurfaceBuilder,
            ),
            const SizedBox(height: 14),
            VideoEventMetaCards(event: _event, dateFmt: dateFmt),
            const SizedBox(height: 14),
            TextField(
              controller: _notesController,
              maxLines: 2,
              decoration: InputDecoration(
                labelText: 'Note de revue (optionnelle)',
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                isDense: true,
              ),
            ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: isSubmitting ? null : () => _submitDecision('false_positive'),
                    icon: const Icon(Icons.cancel_outlined, color: AppColors.success),
                    label: const Text('Faux positif'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: ElevatedButton.icon(
                    onPressed: isSubmitting ? null : () => _submitDecision('confirmed'),
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.danger,
                      foregroundColor: Colors.white,
                    ),
                    icon: const Icon(Icons.check_circle_outline),
                    label: const Text('Confirmer'),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
