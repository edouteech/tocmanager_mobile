import 'dart:convert';
import 'package:http/http.dart' as http;
import '../models/surveillance_models.dart';
import 'api_client.dart';
import 'secure_storage_service.dart';

typedef HttpGetFn = Future<http.Response> Function(Uri url);
typedef HttpPostFn = Future<http.Response> Function(Uri url, {Object? body});
typedef ServerUrlFn = Future<String> Function();

class SurveillanceException implements Exception {
  final String message;
  const SurveillanceException(this.message);

  @override
  String toString() => message;
}

class SurveillanceService {
  final HttpGetFn _httpGet;
  final HttpPostFn _httpPost;
  final ServerUrlFn _serverUrlProvider;

  SurveillanceService({
    HttpGetFn? httpGet,
    HttpPostFn? httpPost,
    ServerUrlFn? serverUrlProvider,
  })  : _httpGet = httpGet ?? ((Uri url) => ApiClient.instance.get(url)),
        _httpPost = httpPost ?? ((Uri url, {Object? body}) => ApiClient.instance.post(url, body: body)),
        _serverUrlProvider = serverUrlProvider ?? SecureStorageService.getServerUrl;

  Future<List<SurveillanceCamera>> fetchCameras({String? magasinId}) async {
    final baseUrl = await _serverUrlProvider();
    final query = <String, String>{};
    if (magasinId != null && magasinId.isNotEmpty) {
      query['magasin_id'] = magasinId;
    }
    final uri = Uri.parse('$baseUrl/surveillance/cameras')
        .replace(queryParameters: query.isNotEmpty ? query : null);
    final response = await _httpGet(uri);
    if (response.statusCode != 200) {
      throw SurveillanceException(_extractError(response.body, 'Impossible de charger les caméras.'));
    }
    final rawList = jsonDecode(response.body) as List<dynamic>;
    return rawList
        .map((item) => SurveillanceCamera.fromMap(Map<String, dynamic>.from(item as Map)))
        .toList();
  }

  Future<VideoEventsPage> fetchEvents({
    String? magasinId,
    String? reviewStatus,
    int page = 1,
    int limit = 25,
  }) async {
    final baseUrl = await _serverUrlProvider();
    final query = <String, String>{
      'page': page.toString(),
      'limit': limit.toString(),
    };
    if (magasinId != null && magasinId.isNotEmpty) {
      query['magasin_id'] = magasinId;
    }
    if (reviewStatus != null && reviewStatus.isNotEmpty) {
      query['review_status'] = reviewStatus;
    }

    final uri = Uri.parse('$baseUrl/surveillance/events').replace(queryParameters: query);
    final response = await _httpGet(uri);
    if (response.statusCode != 200) {
      throw SurveillanceException(_extractError(response.body, 'Impossible de charger les alertes vidéo.'));
    }

    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    final rawItems = (payload['items'] as List<dynamic>?) ?? const [];
    final items = rawItems
        .map((item) => VideoEventModel.fromMap(Map<String, dynamic>.from(item as Map)))
        .toList();
    final rawSummary = payload['summary'];

    return VideoEventsPage(
      items: items,
      total: (payload['total'] as num?)?.toInt() ?? items.length,
      page: (payload['page'] as num?)?.toInt() ?? page,
      pages: (payload['pages'] as num?)?.toInt() ?? 1,
      limit: (payload['limit'] as num?)?.toInt() ?? limit,
      summary: rawSummary is Map
          ? SurveillanceSummaryModel.fromMap(Map<String, dynamic>.from(rawSummary))
          : const SurveillanceSummaryModel(),
    );
  }

  Future<ClipPlaybackTokenModel> requestClipToken(String eventId) async {
    final baseUrl = await _serverUrlProvider();
    final uri = Uri.parse('$baseUrl/surveillance/events/$eventId/clip-token');
    final response = await _httpPost(uri);
    if (response.statusCode != 200) {
      throw SurveillanceException(_extractError(response.body, 'Clip vidéo indisponible.'));
    }

    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    final playbackPath = payload['playback_url'] as String? ?? '';
    return ClipPlaybackTokenModel(
      token: payload['token'] as String? ?? '',
      playbackUrl: playbackPath,
      playbackUri: resolvePlaybackUri(baseUrl, playbackPath),
      expiresIn: (payload['expires_in'] as num?)?.toInt() ?? 300,
      seekOffsetSeconds: (payload['seek_offset_seconds'] as num?)?.toDouble(),
      recordingId: payload['recording_id']?.toString(),
      playbackMode: payload['playback_mode'] as String? ?? 'clip',
    );
  }

  Future<LiveStreamTokenModel> requestLiveToken(String cameraId) async {
    final baseUrl = await _serverUrlProvider();
    final uri = Uri.parse('$baseUrl/surveillance/cameras/$cameraId/live-token');
    final response = await _httpPost(uri);
    if (response.statusCode != 200) {
      throw SurveillanceException(_extractError(response.body, 'Flux direct indisponible.'));
    }

    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    final rawHls = payload['hls_url'] as String?;
    final parsedHls = (rawHls != null && rawHls.trim().isNotEmpty)
        ? resolvePlaybackUri(baseUrl, rawHls)
        : null;
    return LiveStreamTokenModel(
      token: payload['token'] as String? ?? '',
      streamKey: payload['stream_key'] as String? ?? '',
      webrtcUrl: payload['webrtc_url'] as String?,
      hlsUrl: rawHls,
      hlsUri: parsedHls,
      expiresIn: (payload['expires_in'] as num?)?.toInt() ?? 300,
      liveConfigured: payload['live_configured'] as bool? ?? false,
    );
  }

  Future<VideoEventModel> reviewEvent({
    required String eventId,
    required String decision,
    String? reviewNotes,
  }) async {
    final baseUrl = await _serverUrlProvider();
    final uri = Uri.parse('$baseUrl/surveillance/events/$eventId/review');
    final body = <String, dynamic>{'review_status': decision};
    if (reviewNotes != null && reviewNotes.trim().isNotEmpty) {
      body['review_notes'] = reviewNotes.trim();
    }

    final response = await _httpPost(uri, body: jsonEncode(body));
    if (response.statusCode != 200) {
      throw SurveillanceException(_extractError(response.body, 'Échec de l’enregistrement de la décision.'));
    }
    final payload = jsonDecode(response.body) as Map<String, dynamic>;
    return VideoEventModel.fromMap(payload);
  }

  static Uri resolvePlaybackUri(String serverUrl, String playbackPath) {
    final trimmedPath = playbackPath.trim();
    if (trimmedPath.startsWith('http://') || trimmedPath.startsWith('https://')) {
      return Uri.parse(trimmedPath);
    }
    final origin = ApiClient.resolveApiOrigin(serverUrl);
    final normalizedPath = trimmedPath.startsWith('/') ? trimmedPath : '/$trimmedPath';
    return Uri.parse('$origin$normalizedPath');
  }

  String _extractError(String body, String fallback) {
    try {
      final parsed = jsonDecode(body);
      if (parsed is Map && parsed['detail'] is String) {
        return parsed['detail'] as String;
      }
    } catch (_) {
      // Non-JSON error response
    }
    return fallback;
  }
}
