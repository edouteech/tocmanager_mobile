import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:tocmanager/models/store_settings.dart';
import 'package:tocmanager/screens/register_screen.dart';
import 'package:tocmanager/services/registration_service.dart';
import 'package:tocmanager/widgets/onboarding_tips_modal.dart';

void main() {
  group('RegistrationService validation and payload', () {
    test('rejects empty boutique name or invalid email', () {
      expect(
        RegistrationService.validateBoutiqueAndEmail(
          boutiqueName: ' ',
          email: 'owner@shop.bj',
        ),
        isNotNull,
      );
      expect(
        RegistrationService.validateBoutiqueAndEmail(
          boutiqueName: 'Boutique Cotonou',
          email: 'not-an-email',
        ),
        isNotNull,
      );
      expect(
        RegistrationService.validateBoutiqueAndEmail(
          boutiqueName: 'Boutique Cotonou',
          email: 'owner@shop.bj',
        ),
        isNull,
      );
    });

    test('rejects short password or mismatched confirmation', () {
      expect(
        RegistrationService.validatePasswordPair(
          password: '1234567',
          confirmation: '1234567',
        ),
        isNotNull,
      );
      expect(
        RegistrationService.validatePasswordPair(
          password: 'Password1',
          confirmation: 'Password2',
        ),
        isNotNull,
      );
      expect(
        RegistrationService.validatePasswordPair(
          password: 'Password1',
          confirmation: 'Password1',
        ),
        isNull,
      );
    });

    test('StoreSettings defaults to Benin and XOF and preserves country in copyWith', () {
      const defaults = StoreSettings();
      expect(defaults.country, 'Bénin');
      expect(defaults.currency, 'XOF');

      final updated = defaults.copyWith(country: 'Togo');
      expect(updated.country, 'Togo');
      expect(updated.currency, 'XOF');
    });

    test('skipping config uses Benin, XOF, Magasin Principal, free plan and null phone', () {
      final payload = RegistrationService.buildProvisionPayload(
        boutiqueName: 'Boutique Awa',
        skippedConfiguration: true,
        country: 'France',
        currency: 'EUR',
        magasinName: 'Autre',
        phone: '+229 90 00 00 00',
      );
      expect(payload['boutique_name'], 'Boutique Awa');
      expect(payload['country'], 'Bénin');
      expect(payload['currency'], 'XOF');
      expect(payload['magasin_name'], 'Magasin Principal');
      expect(payload['plan_code'], 'free');
      expect(payload['phone'], isNull);
    });

    test('registerCredentials sends expected payload and returns token', () async {
      Map<String, dynamic>? capturedBody;
      final client = MockClient((request) async {
        expect(request.url.path, endsWith('/saas/auth/register-credentials'));
        capturedBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(
          jsonEncode({'access_token': 'onboarding-jwt'}),
          200,
        );
      });

      final service = RegistrationService(httpClient: client);
      final token = await service.registerCredentials(
        boutiqueName: 'Boutique Awa',
        email: 'awa@shop.bj',
        password: 'Password1',
      );

      expect(token, 'onboarding-jwt');
      expect(capturedBody?['full_name'], 'Boutique Awa');
      expect(capturedBody?['username_or_email'], 'awa@shop.bj');
      expect(capturedBody?['password'], 'Password1');
    });

    test('provisionBoutique sends bearer token and free plan', () async {
      String? capturedAuth;
      Map<String, dynamic>? capturedBody;
      final client = MockClient((request) async {
        expect(request.url.path, endsWith('/saas/tenant/provision'));
        capturedAuth = request.headers['Authorization'];
        capturedBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response(
          jsonEncode({
            'access_token': 'access-123',
            'refresh_token': 'refresh-123',
            'boutique_id': 'btq-1',
            'magasin_id': 'mag-1',
            'user': {
              'id': 'user-1',
              'username': 'awa@shop.bj',
              'full_name': 'Boutique Awa',
              'role': 'merchant',
              'is_active': true,
            },
          }),
          200,
        );
      });

      final service = RegistrationService(httpClient: client);
      final result = await service.provisionBoutique(
        onboardingToken: 'onboarding-jwt',
        boutiqueName: 'Boutique Awa',
        skippedConfiguration: true,
        persistSession: false,
      );

      expect(capturedAuth, 'Bearer onboarding-jwt');
      expect(capturedBody?['country'], 'Bénin');
      expect(capturedBody?['plan_code'], 'free');
      expect(result.boutiqueId, 'btq-1');
      expect(result.magasinId, 'mag-1');
    });
  });

  group('RegisterScreen widget flow', () {
    testWidgets('validates step 1 and advances through steps 2 and 3', (tester) async {
      final client = MockClient((request) async {
        return http.Response(
          jsonEncode({'access_token': 'onboarding-jwt'}),
          200,
        );
      });

      await tester.pumpWidget(
        MaterialApp(
          home: RegisterScreen(
            registrationService: RegistrationService(httpClient: client),
          ),
        ),
      );

      await tester.tap(find.byKey(const Key('register_step1_continue')));
      await tester.pump();
      expect(find.text('Veuillez saisir le nom de votre boutique.'), findsOneWidget);

      await tester.enterText(
        find.byKey(const Key('register_boutique_name')),
        'Boutique Awa',
      );
      await tester.enterText(
        find.byKey(const Key('register_email')),
        'awa@shop.bj',
      );
      await tester.tap(find.byKey(const Key('register_step1_continue')));
      await tester.pumpAndSettle();

      expect(find.text('Sécurisez votre compte'), findsOneWidget);

      await tester.enterText(find.byKey(const Key('register_password')), 'Secret123');
      await tester.enterText(
        find.byKey(const Key('register_confirm_password')),
        'Secret123',
      );
      await tester.tap(find.byKey(const Key('register_step2_continue')));
      await tester.pumpAndSettle();

      expect(find.text('Configurer maintenant ?'), findsOneWidget);
      expect(find.text('Plan Gratuit activé par défaut'), findsOneWidget);

      await tester.tap(find.byKey(const Key('register_configure_now')));
      await tester.pumpAndSettle();
      expect(find.text('Bénin'), findsOneWidget);
      expect(find.text('XOF'), findsOneWidget);
    });
  });

  group('OnboardingTipsModal', () {
    testWidgets('steps through tips and calls onCompleted on final button', (tester) async {
      var completed = false;
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: Builder(
              builder: (context) => ElevatedButton(
                onPressed: () => showDialog<void>(
                  context: context,
                  builder: (_) => OnboardingTipsModal(
                    onCompleted: () => completed = true,
                  ),
                ),
                child: const Text('Open'),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Open'));
      await tester.pumpAndSettle();
      expect(find.text('Votre caisse au quotidien'), findsOneWidget);

      await tester.tap(find.byKey(const Key('onboarding_next')));
      await tester.pumpAndSettle();
      expect(find.text('Stock & alertes automatiques'), findsOneWidget);

      await tester.tap(find.byKey(const Key('onboarding_next')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const Key('onboarding_next')));
      await tester.pumpAndSettle();
      expect(find.text('Commencer'), findsOneWidget);

      await tester.tap(find.byKey(const Key('onboarding_next')));
      await tester.pumpAndSettle();
      expect(completed, isTrue);
    });
  });
}
