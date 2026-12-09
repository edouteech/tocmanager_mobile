import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';
import 'package:tocmanager/providers/surveillance_provider.dart';
import 'package:tocmanager/screens/surveillance/fullscreen_video_screen.dart';
import 'package:tocmanager/screens/surveillance/surveillance_live_tab.dart';
import 'package:tocmanager/services/surveillance_service.dart';

void main() {
  test('SurveillanceService and Provider parse live-token response cleanly', () async {
    final service = SurveillanceService(
      serverUrlProvider: () async => 'https://api.tocmanager.locarapide.com/api/v1',
      httpPost: (Uri url, {Object? body}) async {
        expect(url.path, '/api/v1/surveillance/cameras/cam-1/live-token');
        return http.Response(
          jsonEncode({
            'token': 'live-jwt-1',
            'stream_key': 'akp_caisse_1',
            'webrtc_url': 'https://live.example.com/akp_caisse_1/whep?token=live-jwt-1',
            'hls_url': 'https://hls.example.com/akp_caisse_1/index.m3u8?token=live-jwt-1',
            'expires_in': 300,
            'live_configured': true,
          }),
          200,
        );
      },
    );
    final provider = SurveillanceProvider(service: service);
    final token = await provider.requestLiveToken('cam-1');

    expect(token.liveConfigured, isTrue);
    expect(token.streamKey, 'akp_caisse_1');
    expect(
      token.hlsUri.toString(),
      'https://hls.example.com/akp_caisse_1/index.m3u8?token=live-jwt-1',
    );
  });

  testWidgets('SurveillanceLiveTab opens FullscreenVideoScreen with HLS URI on Plein écran tap', (tester) async {
    final service = SurveillanceService(
      serverUrlProvider: () async => 'https://api.tocmanager.locarapide.com/api/v1',
      httpGet: (Uri url) async {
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
        return http.Response(jsonEncode({'items': [], 'total': 0, 'page': 1, 'pages': 1, 'limit': 25}), 200);
      },
      httpPost: (Uri url, {Object? body}) async {
        return http.Response(
          jsonEncode({
            'token': 'live-jwt-1',
            'stream_key': 'akp_caisse_1',
            'webrtc_url': null,
            'hls_url': 'https://hls.example.com/akp_caisse_1/index.m3u8?token=live-jwt-1',
            'expires_in': 300,
            'live_configured': true,
          }),
          200,
        );
      },
    );
    final provider = SurveillanceProvider(service: service);
    await provider.loadCameras(magasinId: 'mag-1');

    await tester.pumpWidget(
      ChangeNotifierProvider<SurveillanceProvider>.value(
        value: provider,
        child: MaterialApp(
          home: Scaffold(
            body: SurveillanceLiveTab(
              activeMagasinId: 'mag-1',
              videoSurfaceBuilder: (_, uri, fs) => Text('LIVE_FS:$fs:${uri.path}'),
            ),
          ),
        ),
      ),
    );

    expect(find.text('Caisse 1'), findsOneWidget);
    await tester.tap(find.text('Plein écran'));
    await tester.pumpAndSettle();

    expect(find.byType(FullscreenVideoScreen), findsOneWidget);
    expect(find.text('LIVE_FS:true:/akp_caisse_1/index.m3u8'), findsOneWidget);
  });
}
