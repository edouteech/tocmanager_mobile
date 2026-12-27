import 'dart:convert';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:crypto/crypto.dart';
import '../models/user.dart';

class SecureStorageService {
  static const _storage = FlutterSecureStorage();

  static const _kAccessToken = 'toc_access_token';
  static const _kRefreshToken = 'toc_refresh_token';
  static const _kUserProfile = 'toc_user_profile';
  static const _kPinHash = 'toc_pin_hash';
  static const _kPinSalt = 'toc_pin_salt';
  static const _kPinLength = 'toc_pin_length';
  static const _kInitialSeedDone = 'toc_initial_seed_done';
  static const _kCurrentBoutiqueId = 'toc_current_boutique_id';
  static const _kCurrentMagasinId = 'toc_current_magasin_id';
  static const _kConsolidatedMode = 'toc_consolidated_mode';
  static const _kOnboardingSeen = 'toc_onboarding_seen';

  /// URL unique de l'API, surchargeable au build via --dart-define=API_URL=...
  static const String apiUrl = String.fromEnvironment(
    'API_URL',
    defaultValue: 'https://api.tocmanager.locarapide.com/api/v1',
  );

  static String get defaultServerUrl => apiUrl;

  /// Indique si le téléversement initial des données préexistantes a été effectué
  static Future<bool> hasInitialSeedDone() async {
    final val = await _storage.read(key: _kInitialSeedDone);
    return val == 'true';
  }

  static Future<void> setInitialSeedDone() async {
    await _storage.write(key: _kInitialSeedDone, value: 'true');
  }

  static Future<void> clearInitialSeedDone() async {
    await _storage.delete(key: _kInitialSeedDone);
  }

  /// Sauvegarde les tokens d'authentification
  static Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    await _storage.write(key: _kAccessToken, value: accessToken);
    await _storage.write(key: _kRefreshToken, value: refreshToken);
  }

  static Future<String?> getAccessToken() async {
    return _storage.read(key: _kAccessToken);
  }

  static Future<String?> getRefreshToken() async {
    return _storage.read(key: _kRefreshToken);
  }

  /// Sauvegarde le profil utilisateur local
  static Future<void> saveUser(AppUser user) async {
    await _storage.write(key: _kUserProfile, value: jsonEncode(user.toMap()));
  }

  static Future<AppUser?> getUser() async {
    final str = await _storage.read(key: _kUserProfile);
    if (str == null) return null;
    try {
      return AppUser.fromMap(jsonDecode(str) as Map<String, dynamic>);
    } catch (_) {
      return null;
    }
  }

  /// Hachage et enregistrement sécurisé du code PIN hors-ligne (4 ou 6 chiffres)
  static Future<void> savePin(String pin) async {
    final cleaned = pin.trim();
    if (!RegExp(r'^\d{4}$|^\d{6}$').hasMatch(cleaned)) {
      throw ArgumentError('Le code PIN doit comporter exactement 4 ou 6 chiffres.');
    }
    final salt = DateTime.now().microsecondsSinceEpoch.toString();
    final combined = '$cleaned:$salt:tocmanager_device_key';
    final hash = sha256.convert(utf8.encode(combined)).toString();

    await _storage.write(key: _kPinSalt, value: salt);
    await _storage.write(key: _kPinHash, value: hash);
    await _storage.write(key: _kPinLength, value: cleaned.length.toString());
  }

  static Future<int> getPinLength() async {
    final raw = await _storage.read(key: _kPinLength);
    return raw == '6' ? 6 : 4;
  }

  static Future<void> clearPinAndTokens() async {
    await _storage.delete(key: _kAccessToken);
    await _storage.delete(key: _kRefreshToken);
    await _storage.delete(key: _kUserProfile);
    await _storage.delete(key: _kPinHash);
    await _storage.delete(key: _kPinSalt);
    await _storage.delete(key: _kPinLength);
    await _storage.delete(key: _kPinLength);
  }

  /// Vérifie si un PIN est déjà enregistré
  static Future<bool> hasPinConfigured() async {
    final hash = await _storage.read(key: _kPinHash);
    return hash != null && hash.isNotEmpty;
  }

  /// Vérification locale du code PIN en mode hors-ligne
  static Future<bool> verifyPin(String pin) async {
    final salt = await _storage.read(key: _kPinSalt);
    final savedHash = await _storage.read(key: _kPinHash);
    if (salt == null || savedHash == null) return false;

    final combined = '$pin:$salt:tocmanager_device_key';
    final computedHash = sha256.convert(utf8.encode(combined)).toString();
    return computedHash == savedHash;
  }

  /// URL du serveur API (fixe et non modifiable)
  static Future<String> getServerUrl() async {
    return apiUrl;
  }

  static Future<void> setServerUrl(String url) async {
    // URL fixe et non modifiable
  }

  static Future<void> saveTenantContext({
    String? boutiqueId,
    String? magasinId,
    bool isConsolidated = false,
  }) async {
    if (boutiqueId != null && boutiqueId.isNotEmpty) {
      await _storage.write(key: _kCurrentBoutiqueId, value: boutiqueId);
    } else {
      await _storage.delete(key: _kCurrentBoutiqueId);
    }
    if (!isConsolidated && magasinId != null && magasinId.isNotEmpty) {
      await _storage.write(key: _kCurrentMagasinId, value: magasinId);
    } else {
      await _storage.delete(key: _kCurrentMagasinId);
    }
    await _storage.write(
      key: _kConsolidatedMode,
      value: isConsolidated ? 'true' : 'false',
    );
  }

  static Future<String?> getCurrentBoutiqueId() async {
    return _storage.read(key: _kCurrentBoutiqueId);
  }

  static Future<String?> getCurrentMagasinId() async {
    return _storage.read(key: _kCurrentMagasinId);
  }

  static Future<bool> isConsolidatedMode() async {
    final val = await _storage.read(key: _kConsolidatedMode);
    return val == 'true';
  }

  static String _onboardingKey(String? userId) {
    final cleaned = (userId ?? '').trim();
    return cleaned.isNotEmpty ? '${_kOnboardingSeen}_$cleaned' : _kOnboardingSeen;
  }

  /// Indique si le modal d'onboarding de première connexion a déjà été affiché
  static Future<bool> hasSeenOnboarding({String? userId}) async {
    final val = await _storage.read(key: _onboardingKey(userId));
    return val == 'true';
  }

  static Future<void> markOnboardingSeen({String? userId}) async {
    await _storage.write(key: _onboardingKey(userId), value: 'true');
  }

  /// Déconnexion / purge de session
  static Future<void> clearSession() async {
    await _storage.delete(key: _kAccessToken);
    await _storage.delete(key: _kRefreshToken);
    await _storage.delete(key: _kUserProfile);
    await _storage.delete(key: _kPinHash);
    await _storage.delete(key: _kPinSalt);
    await _storage.delete(key: _kPinLength);
    await _storage.delete(key: _kInitialSeedDone);
    await _storage.delete(key: _kCurrentBoutiqueId);
    await _storage.delete(key: _kCurrentMagasinId);
    await _storage.delete(key: _kConsolidatedMode);
  }
}
