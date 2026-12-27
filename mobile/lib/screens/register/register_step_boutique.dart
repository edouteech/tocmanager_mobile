import 'package:flutter/material.dart';
import '../../theme/app_theme.dart';
import 'register_stepper_header.dart';

class RegisterStepBoutique extends StatelessWidget {
  final TextEditingController boutiqueController;
  final TextEditingController emailController;
  final String? errorMessage;
  final VoidCallback onContinue;

  const RegisterStepBoutique({
    super.key,
    required this.boutiqueController,
    required this.emailController,
    required this.errorMessage,
    required this.onContinue,
  });

  InputDecoration _inputDecoration({
    required IconData icon,
    required String hint,
  }) {
    return InputDecoration(
      prefixIcon: Icon(icon, size: 20),
      hintText: hint,
      filled: true,
      fillColor: AppColors.background,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: AppColors.divider),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: AppColors.divider),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const RegisterStepperHeader(currentStep: 0),
        const SizedBox(height: 22),
        const Text(
          'Commençons',
          style: TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 4),
        const Text(
          'Renseignez le nom de votre boutique et votre adresse e-mail.',
          style: TextStyle(fontSize: 13, color: AppColors.textMedium),
        ),
        const SizedBox(height: 24),
        if (errorMessage != null) RegisterErrorBanner(message: errorMessage!),
        const Text(
          'Nom de la boutique',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          key: const Key('register_boutique_name'),
          controller: boutiqueController,
          textCapitalization: TextCapitalization.words,
          decoration: _inputDecoration(
            icon: Icons.store_outlined,
            hint: 'Ex: Boutique Awa',
          ),
        ),
        const SizedBox(height: 16),
        const Text(
          'Adresse e-mail',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          key: const Key('register_email'),
          controller: emailController,
          keyboardType: TextInputType.emailAddress,
          decoration: _inputDecoration(
            icon: Icons.mail_outline,
            hint: 'Ex: contact@boutique.bj',
          ),
        ),
        const SizedBox(height: 28),
        ElevatedButton(
          key: const Key('register_step1_continue'),
          onPressed: onContinue,
          style: ElevatedButton.styleFrom(
            backgroundColor: AppColors.primary,
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(vertical: 14),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
            ),
            elevation: 0,
          ),
          child: const Text(
            'Continuer',
            style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
          ),
        ),
      ],
    );
  }
}
