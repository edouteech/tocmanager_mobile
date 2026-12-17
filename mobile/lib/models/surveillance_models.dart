import 'surveillance_camera.dart';
export 'surveillance_camera.dart';

class VideoEventModel {
  final String id;
  final String boutiqueId;
  final String magasinId;
  final String? magasinName;
  final String? cameraId;
  final String? cameraName;
  final String source;
  final String eventType;
  final String severity;
  final DateTime startedAt;
  final DateTime endedAt;
  final String? venteSyncId;
  final String? cashSessionId;
  final String? decaissementSyncId;
  final Map<String, dynamic> metadataJson;
  final String clipStatus;
  final String? recordingId;
  final DateTime? alertTimestamp;
  final double? alertOffsetSeconds;
  final String? aiSummary;
  final double? aiConfidence;
  final String? aiCategory;
  final String reviewStatus;
  final String? reviewNotes;
  final String? reviewedByName;
  final DateTime? reviewedAt;
  final DateTime createdAt;

  const VideoEventModel({
    required this.id,
    required this.boutiqueId,
    required this.magasinId,
    this.magasinName,
    this.cameraId,
    this.cameraName,
    required this.source,
    required this.eventType,
    required this.severity,
    required this.startedAt,
    required this.endedAt,
    this.venteSyncId,
    this.cashSessionId,
    this.decaissementSyncId,
    this.metadataJson = const {},
    required this.clipStatus,
    this.recordingId,
    this.alertTimestamp,
    this.alertOffsetSeconds,
    this.aiSummary,
    this.aiConfidence,
    this.aiCategory,
    required this.reviewStatus,
    this.reviewNotes,
    this.reviewedByName,
    this.reviewedAt,
    required this.createdAt,
  });

  bool get isClipReady => clipStatus.toLowerCase() == 'ready';

  String get eventTypeLabel {
    switch (eventType) {
      case 'sale_refund':
        return 'Remboursement vente';
      case 'sale_cancelled':
        return 'Vente annulée';
      case 'high_discount':
      case 'sale_discount_high':
        return 'Remise élevée';
      case 'after_hours_sale':
        return 'Vente hors horaires';
      case 'after_hours_cash_open':
        return 'Ouverture caisse hors horaires';
      case 'cash_discrepancy':
        return 'Écart de caisse';
      case 'after_hours_expense':
        return 'Décaissement hors horaires';
      case 'decaissement':
        return 'Décaissement';
      case 'suspicious_gesture':
        return 'Geste suspect';
      case 'drawer_open':
        return 'Ouverture tiroir';
      case 'intrusion':
        return 'Intrusion zone sensible';
      case 'manual_incident':
        return 'Incident manuel';
      default:
        return eventType;
    }
  }

  String get reviewStatusLabel {
    switch (reviewStatus) {
      case 'confirmed':
        return 'Confirmé';
      case 'false_positive':
        return 'Faux positif';
      default:
        return 'En attente';
    }
  }

  String get clipStatusLabel {
    switch (clipStatus) {
      case 'ready':
        return 'Clip vidéo prêt à la lecture.';
      case 'uploading':
        return 'Envoi du clip vidéo en cours...';
      case 'local_only':
        return 'Clip conservé localement sur le boîtier.';
      case 'expired':
        return 'Clip vidéo expiré.';
      case 'failed':
        return 'Échec de récupération du clip vidéo par le boîtier local.';
      default:
        return 'Clip en attente de récupération par le boîtier local.';
    }
  }

  String get severityLabel {
    switch (severity) {
      case 'high':
        return 'Critique';
      case 'medium':
        return 'Moyenne';
      default:
        return 'Faible';
    }
  }

  String? get formattedOffsetLabel {
    final offset = alertOffsetSeconds;
    if (offset == null || offset.isNaN || offset < 0) return null;
    final total = offset.floor();
    final hrs = total ~/ 3600;
    final mins = (total % 3600) ~/ 60;
    final secs = total % 60;
    String pad(int n) => n.toString().padLeft(2, '0');
    return hrs > 0 ? '${pad(hrs)}:${pad(mins)}:${pad(secs)}' : '${pad(mins)}:${pad(secs)}';
  }

  String? get confidencePercentLabel {
    final conf = aiConfidence;
    if (conf == null || conf.isNaN) return null;
    final pct = conf <= 1 ? (conf * 100).round() : conf.round();
    return '$pct %';
  }

  factory VideoEventModel.fromMap(Map<String, dynamic> map) {
    final rawMeta = map['metadata_json'];
    return VideoEventModel(
      id: map['id']?.toString() ?? '',
      boutiqueId: map['boutique_id']?.toString() ?? '',
      magasinId: map['magasin_id']?.toString() ?? '',
      magasinName: map['magasin_name'] as String?,
      cameraId: map['camera_id']?.toString(),
      cameraName: map['camera_name'] as String?,
      source: map['source'] as String? ?? 'pos_correlation',
      eventType: map['event_type'] as String? ?? 'manual_incident',
      severity: map['severity'] as String? ?? 'medium',
      startedAt: _parseDate(map['started_at']),
      endedAt: _parseDate(map['ended_at']),
      venteSyncId: map['vente_sync_id']?.toString(),
      cashSessionId: map['cash_session_id']?.toString(),
      decaissementSyncId: map['decaissement_sync_id']?.toString(),
      metadataJson: rawMeta is Map ? Map<String, dynamic>.from(rawMeta) : const {},
      clipStatus: map['clip_status'] as String? ?? 'requested',
      recordingId: map['recording_id']?.toString(),
      alertTimestamp: map['alert_timestamp'] != null ? DateTime.tryParse(map['alert_timestamp'].toString()) : null,
      alertOffsetSeconds: (map['alert_offset_seconds'] as num?)?.toDouble(),
      aiSummary: map['ai_summary'] as String?,
      aiConfidence: (map['ai_confidence'] as num?)?.toDouble(),
      aiCategory: map['ai_category'] as String?,
      reviewStatus: map['review_status'] as String? ?? 'pending',
      reviewNotes: map['review_notes'] as String?,
      reviewedByName: map['reviewed_by_name'] as String?,
      reviewedAt: map['reviewed_at'] != null ? DateTime.tryParse(map['reviewed_at'].toString()) : null,
      createdAt: _parseDate(map['created_at']),
    );
  }

  static DateTime _parseDate(dynamic value) {
    if (value == null) return DateTime.now();
    return DateTime.tryParse(value.toString()) ?? DateTime.now();
  }
}

class VideoEventsPage {
  final List<VideoEventModel> items;
  final int total;
  final int page;
  final int pages;
  final int limit;
  final SurveillanceSummaryModel summary;

  const VideoEventsPage({
    required this.items,
    required this.total,
    required this.page,
    required this.pages,
    required this.limit,
    required this.summary,
  });
}
