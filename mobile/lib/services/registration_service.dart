import 'dart:convert';
import 'package:http/http.dart' as http;
import '../models/user.dart';
import 'secure_storage_service.dart';

class RegistrationResult {
  final AppUser user;
  final String accessToken;
  final String refreshToken;
  final String boutiqueId;
  final String magasinId;

  const RegistrationResult({
    required this.user,
    required this.accessToken,
    required this.refreshToken,
    required this.boutiqueId,
    required this.magasinId,
  });
}

class RegistrationException implements Exception {
  final String message;
  const RegistrationException(this.message);

  @override
  String toString() => message;
}

class RegistrationService {
  static const String defaultCountry = 'Bénin';
  static const String defaultCurrency = 'XOF';
  static const String defaultMagasinName = 'Magasin Principal';
  static const String defaultPlanCode = 'free';
  static const List<String> supportedCountries = [
    'Bénin',
    'Sénégal',
    "Côte d'Ivoire",
    'Cameroun',
    'Togo',
    'Mali',
    'France',
  ];
  static const List<String> supportedCurrencies = ['XOF', 'XAF', 'EUR', 'USD'];

  final http.Client? _httpClient;

  RegistrationService({http.Client? httpClient}) : _httpClient = httpClient;

  static String? validateBoutiqueAndEmail({
    required String boutiqueName,
    required String email,
  }) {
    if (boutiqueName.trim().length < 2) {
      return 'Veuillez saisir le nom de votre boutique.';
    }
    final cleanedEmail = email.trim();
    if (!cleanedEmail.contains('@') ||
        !cleanedEmail.split('@').last.contains('.')) {
      return 'Veuillez saisir une adresse e-mail valide.';
    }
    return null;
  }

  static String? validatePasswordPair({
    required String password,
    required String confirmation,
  }) {
    if (password.length < 6) {
      return 'Le mot de passe doit contenir au moins 6 caractères.';
    }
    if (password != confirmation) {
      return 'Les deux mots de passe ne correspondent pas.';
    }
    return null;
  }

  static Map<String, dynamic> buildProvisionPayload({
    required String boutiqueName,
    required bool skippedConfiguration,
    String? country,
    String? currency,
    String? magasinName,
    String? phone,
  }) {
    final cleanedPhone = (phone ?? '').trim();
    final cleanedMagasin = (magasinName ?? '').trim();
    return {
      'boutique_name': boutiqueName.trim(),
      'company_name': boutiqueName.trim(),
      'country': skippedConfiguration
          ? defaultCountry
          : ((country ?? '').trim().isEmpty ? defaultCountry : country!.trim()),
      'currency': skippedConfiguration
          ? defaultCurrency
          : ((currency ?? '').trim().isEmpty
              ? defaultCurrency
              : currency!.trim()),
      'magasin_name': skippedConfiguration
          ? defaultMagasinName
          : (cleanedMagasin.isEmpty ? defaultMagasinName : cleanedMagasin),
      'phone': skippedConfiguration || cleanedPhone.isEmpty ? null : cleanedPhone,
      'plan_code': defaultPlanCode,
      'billing_cycle': 'monthly',
    };
  }

  Future<String> registerCredentials({
    required String boutiqueName,
    required String email,
    required String password,
  }) async {
    final baseUrl = await SecureStorageService.getServerUrl();
    final uri = Uri.parse('$baseUrl/public/auth/register-credentials');
    final body = jsonEncode({
      'full_name': boutiqueName.trim(),
      'username_or_email': email.trim(),
      'password': password,
    });
    final response = await _post(uri, {'Content-Type': 'application/json'}, body);
    if (response.statusCode == 200) {
      final data = jsonDecode(response.body) as Map<String, dynamic>;
      final token = data['access_token'] as String?;
      if (token == null || token.isEmpty) {
        throw const RegistrationException('Réponse invalide du serveur.');
      }
      return token;
    }
    throw RegistrationException(_extractErrorDetail(response));
  }

  Future<RegistrationResult> provisionBoutique({
    required String onboardingToken,
    required String boutiqueName,
    required bool skippedConfiguration,
    String? country,
    String? currency,
    String? magasinName,
    String? phone,
    bool persistSession = true,
  }) async {
    final baseUrl = await SecureStorageService.getServerUrl();
    final uri = Uri.parse('$baseUrl/public/tenant/provision');
    final payload = buildProvisionPayload(
      boutiqueName: boutiqueName,
      skippedConfiguration: skippedConfiguration,
      country: country,
      currency: currency,
      magasinName: magasinName,
      phone: phone,
    );
    final response = await _post(
      uri,
      {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer $onboardingToken',
      },
      jsonEncode(payload),
    );
    if (response.statusCode != 200) {
      throw RegistrationException(_extractErrorDetail(response));
    }

    final data = jsonDecode(response.body) as Map<String, dynamic>;
    final user = AppUser.fromMap(data['user'] as Map<String, dynamic>);
    final accessToken = data['access_token'] as String;
    final refreshToken = data['refresh_token'] as String;
    final boutiqueId = data['boutique_id'] as String;
    final magasinId = data['magasin_id'] as String;

    if (persistSession) {
      await SecureStorageService.saveTokens(
        accessToken: accessToken,
        refreshToken: refreshToken,
      );
      await SecureStorageService.saveUser(user);
      await SecureStorageService.saveTenantContext(
        boutiqueId: boutiqueId,
        magasinId: magasinId,
        isConsolidated: false,
      );
    }

    return RegistrationResult(
      user: user,
      accessToken: accessToken,
      refreshToken: refreshToken,
      boutiqueId: boutiqueId,
      magasinId: magasinId,
    );
  }

  Future<http.Response> _post(
    Uri uri,
    Map<String, String> headers,
    String body,
  ) {
    final client = _httpClient;
    final future = client != null
        ? client.post(uri, headers: headers, body: body)
        : http.post(uri, headers: headers, body: body);
    return future.timeout(const Duration(seconds: 12));
  }

  String _extractErrorDetail(http.Response response) {
    try {
      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final detail = decoded['detail'];
      if (detail is String && detail.isNotEmpty) return detail;
    } catch (_) {}
    return 'Impossible de finaliser l’inscription (Code ${response.statusCode}).';
  }
}
