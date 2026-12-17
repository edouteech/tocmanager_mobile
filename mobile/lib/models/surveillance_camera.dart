class SurveillanceCamera {
  final String id;
  final String boutiqueId;
  final String magasinId;
  final String? magasinName;
  final String? edgeNodeId;
  final String name;
  final String location;
  final String streamKey;
  final bool isActive;
  final String status;

  const SurveillanceCamera({
    required this.id,
    required this.boutiqueId,
    required this.magasinId,
    this.magasinName,
    this.edgeNodeId,
    required this.name,
    required this.location,
    required this.streamKey,
    required this.isActive,
    required this.status,
  });

  bool get isOnline => status.toLowerCase() == 'online';

  String get locationLabel {
    switch (location.toLowerCase()) {
      case 'caisse':
        return 'Caisse';
      case 'entree':
        return 'Entrée';
      case 'reserve':
        return 'Réserve';
      case 'rayon':
        return 'Rayon';
      default:
        return location;
    }
  }

  factory SurveillanceCamera.fromMap(Map<String, dynamic> map) {
    return SurveillanceCamera(
      id: map['id']?.toString() ?? '',
      boutiqueId: map['boutique_id']?.toString() ?? '',
      magasinId: map['magasin_id']?.toString() ?? '',
      magasinName: map['magasin_name'] as String?,
      edgeNodeId: map['edge_node_id']?.toString(),
      name: map['name'] as String? ?? 'Caméra',
      location: map['location'] as String? ?? 'caisse',
      streamKey: map['stream_key'] as String? ?? '',
      isActive: map['is_active'] as bool? ?? true,
      status: map['status'] as String? ?? 'offline',
    );
  }
}

class SurveillanceSummaryModel {
  final int total;
  final int pending;
  final int confirmed;
  final int falsePositive;

  const SurveillanceSummaryModel({
    this.total = 0,
    this.pending = 0,
    this.confirmed = 0,
    this.falsePositive = 0,
  });

  factory SurveillanceSummaryModel.fromMap(Map<String, dynamic>? map) {
    if (map == null) return const SurveillanceSummaryModel();
    return SurveillanceSummaryModel(
      total: (map['total'] as num?)?.toInt() ?? 0,
      pending: (map['pending'] as num?)?.toInt() ?? 0,
      confirmed: (map['confirmed'] as num?)?.toInt() ?? 0,
      falsePositive: (map['false_positive'] as num?)?.toInt() ?? 0,
    );
  }
}

class ClipPlaybackTokenModel {
  final String token;
  final String playbackUrl;
  final Uri playbackUri;
  final int expiresIn;
  final double? seekOffsetSeconds;
  final String? recordingId;
  final String playbackMode;

  const ClipPlaybackTokenModel({
    required this.token,
    required this.playbackUrl,
    required this.playbackUri,
    required this.expiresIn,
    this.seekOffsetSeconds,
    this.recordingId,
    this.playbackMode = 'clip',
  });
}

class LiveStreamTokenModel {
  final String token;
  final String streamKey;
  final String? webrtcUrl;
  final String? hlsUrl;
  final Uri? hlsUri;
  final int expiresIn;
  final bool liveConfigured;

  const LiveStreamTokenModel({
    required this.token,
    required this.streamKey,
    this.webrtcUrl,
    this.hlsUrl,
    this.hlsUri,
    required this.expiresIn,
    required this.liveConfigured,
  });
}
