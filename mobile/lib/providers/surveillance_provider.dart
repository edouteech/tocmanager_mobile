import 'package:flutter/foundation.dart';
import '../models/surveillance_models.dart';
import '../services/surveillance_service.dart';

class SurveillanceProvider extends ChangeNotifier {
  final SurveillanceService _service;

  SurveillanceProvider({SurveillanceService? service})
      : _service = service ?? SurveillanceService();

  List<VideoEventModel> _events = [];
  List<SurveillanceCamera> _cameras = [];
  SurveillanceSummaryModel _summary = const SurveillanceSummaryModel();
  String _selectedReviewStatus = '';
  bool _isLoadingEvents = false;
  bool _isLoadingCameras = false;
  bool _isSubmittingReview = false;
  String? _errorMessage;

  List<VideoEventModel> get events => _events;
  List<SurveillanceCamera> get cameras => _cameras;
  SurveillanceSummaryModel get summary => _summary;
  String get selectedReviewStatus => _selectedReviewStatus;
  bool get isLoadingEvents => _isLoadingEvents;
  bool get isLoadingCameras => _isLoadingCameras;
  bool get isSubmittingReview => _isSubmittingReview;
  String? get errorMessage => _errorMessage;

  Future<void> loadAll({String? magasinId}) async {
    await Future.wait([
      loadEvents(magasinId: magasinId),
      loadCameras(magasinId: magasinId),
    ]);
  }

  Future<void> loadEvents({String? magasinId}) async {
    _isLoadingEvents = true;
    _errorMessage = null;
    notifyListeners();
    try {
      final page = await _service.fetchEvents(
        magasinId: magasinId,
        reviewStatus: _selectedReviewStatus.isNotEmpty ? _selectedReviewStatus : null,
      );
      _events = page.items;
      _summary = page.summary;
    } catch (e) {
      _errorMessage = e.toString();
    } finally {
      _isLoadingEvents = false;
      notifyListeners();
    }
  }

  Future<void> loadCameras({String? magasinId}) async {
    _isLoadingCameras = true;
    _errorMessage = null;
    notifyListeners();
    try {
      _cameras = await _service.fetchCameras(magasinId: magasinId);
    } catch (e) {
      _errorMessage = e.toString();
    } finally {
      _isLoadingCameras = false;
      notifyListeners();
    }
  }

  Future<void> setReviewStatusFilter(String status, {String? magasinId}) async {
    _selectedReviewStatus = status;
    await loadEvents(magasinId: magasinId);
  }

  Future<ClipPlaybackTokenModel> requestClipToken(String eventId) {
    return _service.requestClipToken(eventId);
  }

  Future<LiveStreamTokenModel> requestLiveToken(String cameraId) {
    return _service.requestLiveToken(cameraId);
  }

  Future<VideoEventModel?> reviewEvent({
    required String eventId,
    required String decision,
    String? reviewNotes,
  }) async {
    _isSubmittingReview = true;
    _errorMessage = null;
    notifyListeners();
    try {
      final updated = await _service.reviewEvent(
        eventId: eventId,
        decision: decision,
        reviewNotes: reviewNotes,
      );
      _events = _events
          .map((item) => item.id == updated.id ? updated : item)
          .where((item) =>
              _selectedReviewStatus.isEmpty || item.reviewStatus == _selectedReviewStatus)
          .toList();
      _recomputeLocalSummaryIfFallback();
      return updated;
    } catch (e) {
      _errorMessage = e.toString();
      return null;
    } finally {
      _isSubmittingReview = false;
      notifyListeners();
    }
  }

  void _recomputeLocalSummaryIfFallback() {
    if (_selectedReviewStatus.isNotEmpty) return;
    var pending = 0;
    var confirmed = 0;
    var falsePositive = 0;
    for (final ev in _events) {
      if (ev.reviewStatus == 'confirmed') {
        confirmed++;
      } else if (ev.reviewStatus == 'false_positive') {
        falsePositive++;
      } else {
        pending++;
      }
    }
    _summary = SurveillanceSummaryModel(
      total: _events.length,
      pending: pending,
      confirmed: confirmed,
      falsePositive: falsePositive,
    );
  }

  void reset() {
    _events = [];
    _cameras = [];
    _summary = const SurveillanceSummaryModel();
    _selectedReviewStatus = '';
    _isLoadingEvents = false;
    _isLoadingCameras = false;
    _isSubmittingReview = false;
    _errorMessage = null;
    notifyListeners();
  }
}
