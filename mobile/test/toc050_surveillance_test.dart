import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:provider/provider.dart';
import 'package:tocmanager/models/surveillance_models.dart';
import 'package:tocmanager/models/user.dart';
import 'package:tocmanager/providers/auth_provider.dart';
import 'package:tocmanager/providers/surveillance_provider.dart';
import 'package:tocmanager/providers/tenant_provider.dart';
import 'package:tocmanager/screens/surveillance/clip_video_player_widget.dart';
import 'package:tocmanager/screens/surveillance/fullscreen_video_screen.dart';
import 'package:tocmanager/screens/surveillance_screen.dart';
import 'package:tocmanager/services/api_client.dart';
import 'package:tocmanager/services/surveillance_service.dart';
import 'package:tocmanager/widgets/app_drawer.dart';

Future<AuthProvider> _buildLoggedAuth(Map<String, dynamic> userMap) async {
  final mockClient = MockClient((_) async {
    return http.Response(
      jsonEncode({
        'access_token': 'tok-test',
        'refresh_token': 'ref-test',
        'user': userMap,
      }),
      200,
    );
  });
  final auth = AuthProvider(httpClient: mockClient);
  await auth.login(usernameOrEmail: 'tester', password: 'secret');
  return auth;
}

SurveillanceService _buildFakeService({
  List<String>? recordedCalls,
  bool failReview = false,
}) {
  return SurveillanceService(
    serverUrlProvider: () async => 'https://api.tocmanager.locarapide.com/api/v1',
    httpGet: (Uri url) async {
      recordedCalls?.add('GET ${url.toString()}');
      if (url.path.endsWith('/cameras')) {
        return http.Response(
          jsonEncode([
            {
              'id': 'cam-1',
              'boutique_id': 'btq-1',
              'magasin_id': 'mag-1',
              'magasin_name': 'Akpakpa',
              'name': 'Caisse 1',
              'location': 'caisse',
              'stream_key': 'akp_caisse_1',
              'is_active': true,
              'status': 'online',
            }
          ]),
          200,
        );
      }
      return http.Response(
        jsonEncode({
          'items': [
            {
              'id': 'evt-1',
              'boutique_id': 'btq-1',
              'magasin_id': 'mag-1',
              'magasin_name': 'Akpakpa',
              'camera_id': 'cam-1',
              'camera_name': 'Caisse 1',
              'source': 'pos_correlation',
              'event_type': 'sale_refund',
              'severity': 'high',
              'started_at': '2026-12-08T10:00:00Z',
              'ended_at': '2026-12-08T10:01:00Z',
              'clip_status': 'ready',
              'ai_summary': 'Remboursement sans client visible.',
              'ai_confidence': 0.92,
              'review_status': 'pending',
              'created_at': '2026-12-08T10:01:00Z',
            }
          ],
          'total': 1,
          'page': 1,
          'pages': 1,
          'limit': 25,
          'summary': {'total': 1, 'pending': 1, 'confirmed': 0, 'false_positive': 0},
        }),
        200,
      );
    },
    httpPost: (Uri url, {Object? body}) async {
      recordedCalls?.add('POST ${url.toString()}');
      if (url.path.endsWith('/clip-token')) {
        return http.Response(
          jsonEncode({
            'token': 'clip-tok-1',
            'playback_url': '/api/v1/surveillance/events/evt-1/clip?token=clip-tok-1',
            'expires_in': 300,
          }),
          200,
        );
      }
      if (failReview) {
        return http.Response(jsonEncode({'detail': 'Erreur revue'}), 400);
      }
      return http.Response(
        jsonEncode({
          'id': 'evt-1',
          'boutique_id': 'btq-1',
          'magasin_id': 'mag-1',
          'magasin_name': 'Akpakpa',
          'camera_id': 'cam-1',
          'camera_name': 'Caisse 1',
          'source': 'pos_correlation',
          'event_type': 'sale_refund',
          'severity': 'high',
          'started_at': '2026-12-08T10:00:00Z',
          'ended_at': '2026-12-08T10:01:00Z',
          'clip_status': 'ready',
          'review_status': 'false_positive',
          'review_notes': 'RAS',
          'created_at': '2026-12-08T10:01:00Z',
        }),
        200,
      );
    },
  );
}

void main() {
  setUpAll(() {
    TestWidgetsFlutterBinding.ensureInitialized();
  });

  setUp(() {
    FlutterSecureStorage.setMockInitialValues({});
  });

  group('TOC-050 Mobile Video Alerts, RBAC & Player', () {
    test('AppUser enforces canViewSurveillance and granular canViewSurveillanceLive', () {
      const owner = AppUser(id: '1', username: 'o', role: 'owner');
      const storeAdmin = AppUser(id: '2', username: 'sa', role: 'store_admin');
      const managerNoLive = AppUser(
        id: '3',
        username: 'mg1',
        role: 'manager',
        permissions: ['surveillance.view'],
      );
      const managerWithLive = AppUser(
        id: '4',
        username: 'mg2',
        role: 'manager',
        permissions: ['surveillance.live'],
      );
      const cashier = AppUser(id: '5', username: 'c', role: 'cashier');
      const superadmin = AppUser(id: '6', username: 'su', role: 'superadmin');

      expect(owner.canViewSurveillance, isTrue);
      expect(owner.canViewSurveillanceLive, isTrue);
      expect(storeAdmin.canViewSurveillance, isTrue);
      expect(storeAdmin.canViewSurveillanceLive, isTrue);

      expect(managerNoLive.canViewSurveillance, isTrue);
      expect(managerNoLive.canViewSurveillanceLive, isFalse);

      expect(managerWithLive.canViewSurveillance, isTrue);
      expect(managerWithLive.canViewSurveillanceLive, isTrue);

      expect(cashier.canViewSurveillance, isFalse);
      expect(cashier.canViewSurveillanceLive, isFalse);

      expect(superadmin.canViewSurveillance, isFalse);
      expect(superadmin.canViewSurveillanceLive, isFalse);
    });

    test('resolveApiOrigin and resolvePlaybackUri never duplicate /api/v1', () {
      expect(
        ApiClient.resolveApiOrigin('https://api.tocmanager.locarapide.com/api/v1'),
        'https://api.tocmanager.locarapide.com',
      );
      expect(
        ApiClient.resolveApiOrigin('http://192.168.1.25:8000/api/v1'),
        'http://192.168.1.25:8000',
      );

      final resolved = SurveillanceService.resolvePlaybackUri(
        'https://api.tocmanager.locarapide.com/api/v1',
        '/api/v1/surveillance/events/evt-1/clip?token=abc',
      );
      expect(
        resolved.toString(),
        'https://api.tocmanager.locarapide.com/api/v1/surveillance/events/evt-1/clip?token=abc',
      );

      final absResolved = SurveillanceService.resolvePlaybackUri(
        'https://api.tocmanager.locarapide.com/api/v1',
        'https://cdn.example.com/clips/evt-1.mp4',
      );
      expect(absResolved.toString(), 'https://cdn.example.com/clips/evt-1.mp4');
    });

    test('SurveillanceProvider loads cameras/events, filters and reviews incidents', () async {
      final calls = <String>[];
      final provider = SurveillanceProvider(service: _buildFakeService(recordedCalls: calls));

      await provider.loadAll(magasinId: 'mag-1');
      expect(provider.cameras.length, 1);
      expect(provider.events.length, 1);
      expect(provider.summary.pending, 1);
      expect(calls.any((c) => c.contains('magasin_id=mag-1')), isTrue);

      await provider.setReviewStatusFilter('pending', magasinId: 'mag-1');
      expect(calls.any((c) => c.contains('review_status=pending')), isTrue);

      await provider.setReviewStatusFilter('', magasinId: 'mag-1');
      final updated = await provider.reviewEvent(
        eventId: 'evt-1',
        decision: 'false_positive',
        reviewNotes: 'RAS',
      );
      expect(updated?.reviewStatus, 'false_positive');
      expect(provider.events.first.reviewStatus, 'false_positive');
      expect(provider.summary.falsePositive, 1);
      expect(provider.summary.pending, 0);

      final token = await provider.requestClipToken('evt-1');
      expect(
        token.playbackUri.toString(),
        'https://api.tocmanager.locarapide.com/api/v1/surveillance/events/evt-1/clip?token=clip-tok-1',
      );
    });

    testWidgets('AppDrawer hides Vidéosurveillance for cashier and shows it for manager', (tester) async {
      tester.view.physicalSize = const Size(500, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final cashierAuth = await _buildLoggedAuth({'id': 'u-c', 'username': 'c', 'role': 'cashier'});
      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: cashierAuth),
            ChangeNotifierProvider<TenantProvider>(create: (_) => TenantProvider()),
          ],
          child: MaterialApp(
            theme: ThemeData(drawerTheme: const DrawerThemeData(width: 360)),
            home: Scaffold(body: AppDrawer(currentIndex: 0, onNav: (_) {})),
          ),
        ),
      );
      expect(find.text('Vidéosurveillance'), findsNothing);

      final managerAuth = await _buildLoggedAuth({'id': 'u-m', 'username': 'm', 'role': 'manager'});
      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: managerAuth),
            ChangeNotifierProvider<TenantProvider>(create: (_) => TenantProvider()),
          ],
          child: MaterialApp(
            theme: ThemeData(drawerTheme: const DrawerThemeData(width: 360)),
            home: Scaffold(body: AppDrawer(currentIndex: 0, onNav: (_) {})),
          ),
        ),
      );
      await tester.drag(find.byType(ListView), const Offset(0, -300));
      await tester.pump();
      expect(find.text('Vidéosurveillance'), findsOneWidget);
    });

    testWidgets('SurveillanceScreen guards cashier and toggles Direct tab by surveillance.live', (tester) async {
      final cashierAuth = await _buildLoggedAuth({'id': 'u-c', 'username': 'c', 'role': 'cashier'});
      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: cashierAuth),
            ChangeNotifierProvider<TenantProvider>(create: (_) => TenantProvider()),
            ChangeNotifierProvider<SurveillanceProvider>(
              create: (_) => SurveillanceProvider(service: _buildFakeService()),
            ),
          ],
          child: const MaterialApp(home: SurveillanceScreen()),
        ),
      );
      expect(find.text('Accès Réservé aux Responsables'), findsOneWidget);

      final managerNoLive = await _buildLoggedAuth({
        'id': 'u-m',
        'username': 'm',
        'role': 'manager',
        'permissions': ['surveillance.view'],
      });
      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: managerNoLive),
            ChangeNotifierProvider<TenantProvider>(create: (_) => TenantProvider()),
            ChangeNotifierProvider<SurveillanceProvider>(
              create: (_) => SurveillanceProvider(service: _buildFakeService()),
            ),
          ],
          child: MaterialApp(
            home: SurveillanceScreen(
              videoSurfaceBuilder: (_, uri, isFs) => Text('SURFACE:${uri.path}'),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Alertes'), findsOneWidget);
      expect(find.text('Caméras'), findsOneWidget);
      expect(find.text('Direct'), findsNothing);

      final managerWithLive = await _buildLoggedAuth({
        'id': 'u-m2',
        'username': 'm2',
        'role': 'manager',
        'permissions': ['surveillance.live'],
      });
      await tester.pumpWidget(
        MultiProvider(
          providers: [
            ChangeNotifierProvider<AuthProvider>.value(value: managerWithLive),
            ChangeNotifierProvider<TenantProvider>(create: (_) => TenantProvider()),
            ChangeNotifierProvider<SurveillanceProvider>(
              create: (_) => SurveillanceProvider(service: _buildFakeService()),
            ),
          ],
          child: MaterialApp(
            home: SurveillanceScreen(
              videoSurfaceBuilder: (_, uri, isFs) => Text('SURFACE:${uri.path}'),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Direct'), findsOneWidget);
    });

    testWidgets('ClipVideoPlayerWidget skips token on requested, fetches on ready and supports Portrait/Landscape fullscreen', (tester) async {
      final calls = <String>[];
      final provider = SurveillanceProvider(service: _buildFakeService(recordedCalls: calls));

      final requestedEvent = VideoEventModel(
        id: 'evt-req',
        boutiqueId: 'btq-1',
        magasinId: 'mag-1',
        source: 'pos_correlation',
        eventType: 'sale_refund',
        severity: 'high',
        startedAt: DateTime(2026, 12, 8, 10),
        endedAt: DateTime(2026, 12, 8, 10, 1),
        clipStatus: 'requested',
        reviewStatus: 'pending',
        createdAt: DateTime(2026, 12, 8, 10, 1),
      );

      await tester.pumpWidget(
        ChangeNotifierProvider<SurveillanceProvider>.value(
          value: provider,
          child: MaterialApp(
            home: Scaffold(
              body: ClipVideoPlayerWidget(
                event: requestedEvent,
                videoSurfaceBuilder: (_, uri, fs) => Text('SURFACE:$fs:${uri.path}'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('Clip vidéo indisponible pour le moment'), findsOneWidget);
      expect(calls.where((c) => c.contains('clip-token')), isEmpty);

      final readyEvent = VideoEventModel(
        id: 'evt-1',
        boutiqueId: 'btq-1',
        magasinId: 'mag-1',
        cameraName: 'Caisse 1',
        source: 'pos_correlation',
        eventType: 'sale_refund',
        severity: 'high',
        startedAt: DateTime(2026, 12, 8, 10),
        endedAt: DateTime(2026, 12, 8, 10, 1),
        clipStatus: 'ready',
        reviewStatus: 'pending',
        createdAt: DateTime(2026, 12, 8, 10, 1),
      );

      await tester.pumpWidget(
        ChangeNotifierProvider<SurveillanceProvider>.value(
          value: provider,
          child: MaterialApp(
            home: Scaffold(
              body: ClipVideoPlayerWidget(
                event: readyEvent,
                videoSurfaceBuilder: (_, uri, fs) => Text('SURFACE:$fs:${uri.path}'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(calls.where((c) => c.contains('clip-token')).length, 1);
      expect(find.text('SURFACE:false:/api/v1/surveillance/events/evt-1/clip'), findsOneWidget);

      await tester.tap(find.text('Plein écran'));
      await tester.pumpAndSettle();
      expect(find.byType(FullscreenVideoScreen), findsOneWidget);
      expect(find.text('SURFACE:true:/api/v1/surveillance/events/evt-1/clip'), findsOneWidget);

      // Verify both Portrait and Landscape controls adapt with viewport orientation
      addTearDown(tester.view.reset);
      tester.view.devicePixelRatio = 1.0;

      tester.view.physicalSize = const Size(390, 844);
      await tester.pumpWidget(
        MaterialApp(
          home: FullscreenVideoScreen(
            title: 'Caisse 1',
            playbackUri: Uri.parse('https://api.tocmanager.locarapide.com/api/v1/surveillance/events/evt-1/clip?token=t'),
            videoSurfaceBuilder: (_, uri, fs) => Text('PORTRAIT:$fs'),
          ),
        ),
      );
      await tester.pump();
      expect(find.text('Mode Paysage'), findsOneWidget);
      expect(find.text('PORTRAIT:true'), findsOneWidget);

      tester.view.physicalSize = const Size(844, 390);
      await tester.pumpWidget(
        MaterialApp(
          home: FullscreenVideoScreen(
            title: 'Caisse 1',
            playbackUri: Uri.parse('https://api.tocmanager.locarapide.com/api/v1/surveillance/events/evt-1/clip?token=t'),
            videoSurfaceBuilder: (_, uri, fs) => Text('LANDSCAPE:$fs'),
          ),
        ),
      );
      await tester.pump();
      expect(find.text('Mode Portrait'), findsOneWidget);
      expect(find.text('LANDSCAPE:true'), findsOneWidget);
    });

    test('VideoEventModel exposes localized label for failed clip status', () {
      final failedEvent = VideoEventModel.fromMap({
        'id': 'evt-failed',
        'boutique_id': 'btq-1',
        'magasin_id': 'mag-1',
        'source': 'edge',
        'event_type': 'suspicious_gesture',
        'severity': 'medium',
        'started_at': '2026-12-09T09:42:00Z',
        'ended_at': '2026-12-09T09:42:01Z',
        'clip_status': 'failed',
        'review_status': 'pending',
        'created_at': '2026-12-09T09:42:02Z',
      });

      expect(failedEvent.isClipReady, isFalse);
      expect(
        failedEvent.clipStatusLabel,
        'Échec de récupération du clip vidéo par le boîtier local.',
      );
    });

    test('VideoEventModel exposes localized French labels for all POS, Edge and legacy event types', () {
      VideoEventModel buildEvent(String eventType) {
        return VideoEventModel.fromMap({
          'id': 'evt-$eventType',
          'boutique_id': 'btq-1',
          'magasin_id': 'mag-1',
          'source': 'pos_correlation',
          'event_type': eventType,
          'severity': 'high',
          'started_at': '2026-12-09T09:42:00Z',
          'ended_at': '2026-12-09T09:42:30Z',
          'clip_status': 'requested',
          'review_status': 'pending',
          'created_at': '2026-12-09T09:42:30Z',
        });
      }

      expect(buildEvent('high_discount').eventTypeLabel, 'Remise élevée');
      expect(buildEvent('sale_discount_high').eventTypeLabel, 'Remise élevée');
      expect(buildEvent('after_hours_sale').eventTypeLabel, 'Vente hors horaires');
      expect(buildEvent('sale_cancelled').eventTypeLabel, 'Vente annulée');
      expect(buildEvent('after_hours_cash_open').eventTypeLabel, 'Ouverture caisse hors horaires');
      expect(buildEvent('after_hours_expense').eventTypeLabel, 'Décaissement hors horaires');
      expect(buildEvent('decaissement').eventTypeLabel, 'Décaissement');
      expect(buildEvent('intrusion').eventTypeLabel, 'Intrusion zone sensible');
    });

    test('VideoEventModel parses recording timestamp offset and formats label', () async {
      final ev = VideoEventModel.fromMap({
        'id': 'evt-rec-1',
        'boutique_id': 'btq-1',
        'magasin_id': 'mag-1',
        'source': 'edge',
        'event_type': 'drawer_open',
        'severity': 'high',
        'started_at': '2026-12-17T10:02:05Z',
        'ended_at': '2026-12-17T10:02:10Z',
        'clip_status': 'ready',
        'recording_id': 'rec-1',
        'alert_timestamp': '2026-12-17T10:02:05Z',
        'alert_offset_seconds': 125.0,
        'review_status': 'pending',
        'created_at': '2026-12-17T10:02:05Z',
      });
      expect(ev.recordingId, 'rec-1');
      expect(ev.alertOffsetSeconds, 125.0);
      expect(ev.formattedOffsetLabel, '02:05');

      final svc = SurveillanceService(
        serverUrlProvider: () async => 'https://api.tocmanager.locarapide.com/api/v1',
        httpPost: (Uri url, {Object? body}) async {
          return http.Response(
            jsonEncode({
              'token': 'clip-tok-rec',
              'playback_url': '/api/v1/surveillance/events/evt-rec-1/clip?token=clip-tok-rec',
              'expires_in': 300,
              'seek_offset_seconds': 125.0,
              'recording_id': 'rec-1',
              'playback_mode': 'recording',
            }),
            200,
          );
        },
      );
      final tok = await svc.requestClipToken('evt-rec-1');
      expect(tok.seekOffsetSeconds, 125.0);
      expect(tok.recordingId, 'rec-1');
      expect(tok.playbackMode, 'recording');
    });
  });
}
