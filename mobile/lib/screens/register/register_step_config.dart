import 'package:flutter/material.dart';
import '../../services/registration_service.dart';
import '../../theme/app_theme.dart';
import 'register_stepper_header.dart';

class RegisterStepConfig extends StatelessWidget {
  final bool showForm;
  final String selectedCountry;
  final String selectedCurrency;
  final TextEditingController magasinController;
  final TextEditingController phoneController;
  final String? errorMessage;
  final bool isLoading;
  final VoidCallback onExpandForm;
  final ValueChanged<String> onCountryChanged;
  final ValueChanged<String> onCurrencyChanged;
  final VoidCallback onSaveAndEnter;
  final VoidCallback onSkip;

  const RegisterStepConfig({
    super.key,
    required this.showForm,
    required this.selectedCountry,
    required this.selectedCurrency,
    required this.magasinController,
    required this.phoneController,
    required this.errorMessage,
    required this.isLoading,
    required this.onExpandForm,
    required this.onCountryChanged,
    required this.onCurrencyChanged,
    required this.onSaveAndEnter,
    required this.onSkip,
  });

  InputDecoration _compactDecoration({String? hint}) {
    return InputDecoration(
      hintText: hint,
      filled: true,
      fillColor: Colors.white,
      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.divider),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(10),
        borderSide: const BorderSide(color: AppColors.divider),
      ),
    );
  }

  Widget _buildConfigCard() {
    return Container(
      padding: const EdgeInsets.all(14),
      margin: const EdgeInsets.only(bottom: 18),
      decoration: BoxDecoration(
        color: AppColors.background,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.divider),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Pays',
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 5),
                    DropdownButtonFormField<String>(
                      initialValue: selectedCountry,
                      decoration: _compactDecoration(),
                      items: RegistrationService.supportedCountries
                          .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                          .toList(),
                      onChanged: isLoading
                          ? null
                          : (val) {
                              if (val != null) onCountryChanged(val);
                            },
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'Devise',
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 5),
                    DropdownButtonFormField<String>(
                      initialValue: selectedCurrency,
                      decoration: _compactDecoration(),
                      items: RegistrationService.supportedCurrencies
                          .map((c) => DropdownMenuItem(value: c, child: Text(c)))
                          .toList(),
                      onChanged: isLoading
                          ? null
                          : (val) {
                              if (val != null) onCurrencyChanged(val);
                            },
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          const Text(
            'Magasin principal',
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 5),
          TextField(
            key: const Key('register_magasin_name'),
            controller: magasinController,
            decoration: _compactDecoration(hint: 'Magasin Principal'),
          ),
          const SizedBox(height: 12),
          const Text(
            'Téléphone (optionnel)',
            style: TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 5),
          TextField(
            key: const Key('register_phone'),
            controller: phoneController,
            keyboardType: TextInputType.phone,
            decoration: _compactDecoration(hint: 'Laisser vide si non défini'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const RegisterStepperHeader(currentStep: 2),
        const SizedBox(height: 20),
        Align(
          alignment: Alignment.centerLeft,
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 6),
            decoration: BoxDecoration(
              color: AppColors.successLight,
              borderRadius: BorderRadius.circular(99),
            ),
            child: const Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.check_circle_outline, color: AppColors.success, size: 15),
                SizedBox(width: 6),
                Text(
                  'Plan Gratuit activé par défaut',
                  style: TextStyle(
                    color: AppColors.success,
                    fontSize: 11.5,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),
        const Text(
          'Configurer maintenant ?',
          style: TextStyle(
            fontSize: 19,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.all(13),
          margin: const EdgeInsets.only(bottom: 18),
          decoration: BoxDecoration(
            color: AppColors.primarySurface,
            borderRadius: BorderRadius.circular(14),
            border: Border.all(color: AppColors.primary.withAlpha(65)),
          ),
          child: const Text(
            'Définissez la localisation, la devise et votre magasin principal maintenant ou plus tard. Tout reste modifiable dans Paramètres.',
            style: TextStyle(fontSize: 12.5, color: AppColors.textMedium, height: 1.4),
          ),
        ),
        if (errorMessage != null) RegisterErrorBanner(message: errorMessage!),
        if (showForm) _buildConfigCard(),
        ElevatedButton(
          key: Key(showForm ? 'register_save_enter' : 'register_configure_now'),
          onPressed: isLoading ? null : (showForm ? onSaveAndEnter : onExpandForm),
          style: ElevatedButton.styleFrom(
            backgroundColor: AppColors.primary,
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(vertical: 14),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
            elevation: 0,
          ),
          child: isLoading
              ? const SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(color: Colors.white, strokeWidth: 2),
                )
              : Text(
                  showForm ? 'Enregistrer et accéder' : 'Oui, configurer maintenant',
                  style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
                ),
        ),
        const SizedBox(height: 10),
        OutlinedButton(
          key: const Key('register_skip_config'),
          onPressed: isLoading ? null : onSkip,
          style: OutlinedButton.styleFrom(
            foregroundColor: AppColors.textDark,
            padding: const EdgeInsets.symmetric(vertical: 13),
            side: const BorderSide(color: AppColors.divider),
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
          child: const Text(
            'Faire ça plus tard',
            style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
          ),
        ),
      ],
    );
  }
}
