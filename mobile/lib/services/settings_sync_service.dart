import 'dart:convert';
import '../models/store_settings.dart';
import 'api_client.dart';
import 'registration_service.dart';
import 'secure_storage_service.dart';

class SettingsSyncService {
  SettingsSyncService._();
  static final SettingsSyncService instance = SettingsSyncService._();

  Future<StoreSettings?> fetchRemoteSettings(StoreSettings currentLocal) async {
    try {
      final baseUrl = await SecureStorageService.getServerUrl();
      final res = await ApiClient.instance.get(Uri.parse('$baseUrl/settings'));
      if (res.statusCode != 200) return null;

      final data = jsonDecode(res.body) as Map<String, dynamic>;
      final remoteName = (data['store_name'] as String?)?.trim() ?? '';
      final remoteCurrency = (data['currency'] as String?)?.trim() ?? '';
      final remoteCountry = (data['country'] as String?)?.trim() ?? '';

      return currentLocal.copyWith(
        name: remoteName.isNotEmpty ? remoteName : currentLocal.name,
        currency: remoteCurrency.isNotEmpty ? remoteCurrency : currentLocal.currency,
        country: remoteCountry.isNotEmpty
            ? remoteCountry
            : (currentLocal.country.isNotEmpty
                ? currentLocal.country
                : RegistrationService.defaultCountry),
        phone: (data['phone'] as String?) ?? '',
        email: (data['email'] as String?) ?? '',
        address: (data['address'] as String?) ?? '',
      );
    } catch (_) {
      return null;
    }
  }

  Future<bool> pushRemoteSettings(StoreSettings settings) async {
    try {
      final baseUrl = await SecureStorageService.getServerUrl();
      final body = jsonEncode({
        'store_name': settings.name.trim(),
        'currency': settings.currency.trim(),
        'country': settings.country.trim().isEmpty
            ? RegistrationService.defaultCountry
            : settings.country.trim(),
        'phone': settings.phone.trim().isEmpty ? null : settings.phone.trim(),
        'email': settings.email.trim().isEmpty ? null : settings.email.trim(),
        'address': settings.address.trim().isEmpty ? null : settings.address.trim(),
      });
      final res = await ApiClient.instance.put(
        Uri.parse('$baseUrl/settings'),
        body: body,
      );
      return res.statusCode == 200;
    } catch (_) {
      return false;
    }
  }
}
