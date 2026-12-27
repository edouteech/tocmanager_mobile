import 'package:flutter/material.dart';
import '../../theme/app_theme.dart';
import 'register_stepper_header.dart';

class RegisterStepPassword extends StatefulWidget {
  final String boutiqueName;
  final String email;
  final TextEditingController passwordController;
  final TextEditingController confirmController;
  final String? errorMessage;
  final bool isLoading;
  final VoidCallback onContinue;

  const RegisterStepPassword({
    super.key,
    required this.boutiqueName,
    required this.email,
    required this.passwordController,
    required this.confirmController,
    required this.errorMessage,
    required this.isLoading,
    required this.onContinue,
  });

  @override
  State<RegisterStepPassword> createState() => _RegisterStepPasswordState();
}

class _RegisterStepPasswordState extends State<RegisterStepPassword> {
  bool _obscurePassword = true;
  bool _obscureConfirm = true;

  int _passwordStrength(String value) {
    if (value.length < 6) return 1;
    final hasUpper = RegExp(r'[A-Z]').hasMatch(value);
    final hasDigit = RegExp(r'[0-9]').hasMatch(value);
    if (value.length >= 8 && hasUpper && hasDigit) return 3;
    return 2;
  }

  InputDecoration _inputDecoration({
    required bool obscure,
    required VoidCallback onToggle,
    required String hint,
  }) {
    return InputDecoration(
      prefixIcon: const Icon(Icons.lock_outline, size: 20),
      suffixIcon: IconButton(
        icon: Icon(
          obscure ? Icons.visibility_off_outlined : Icons.visibility_outlined,
          size: 20,
        ),
        onPressed: onToggle,
      ),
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
    final strength = _passwordStrength(widget.passwordController.text);
    final barColor = strength == 3 ? AppColors.success : AppColors.warning;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const RegisterStepperHeader(currentStep: 1),
        const SizedBox(height: 22),
        const Text(
          'Sécurisez votre compte',
          style: TextStyle(
            fontSize: 20,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          'Pour ${widget.boutiqueName} (${widget.email})',
          style: const TextStyle(fontSize: 13, color: AppColors.textMedium),
        ),
        const SizedBox(height: 24),
        if (widget.errorMessage != null)
          RegisterErrorBanner(message: widget.errorMessage!),
        const Text(
          'Mot de passe',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          key: const Key('register_password'),
          controller: widget.passwordController,
          obscureText: _obscurePassword,
          onChanged: (_) => setState(() {}),
          decoration: _inputDecoration(
            obscure: _obscurePassword,
            onToggle: () =>
                setState(() => _obscurePassword = !_obscurePassword),
            hint: 'Minimum 6 caractères',
          ),
        ),
        const SizedBox(height: 6),
        Row(
          children: [
            for (var i = 1; i <= 3; i++) ...[
              Expanded(
                child: Container(
                  height: 3,
                  decoration: BoxDecoration(
                    color: i <= strength && widget.passwordController.text.isNotEmpty
                        ? barColor
                        : AppColors.divider,
                    borderRadius: BorderRadius.circular(99),
                  ),
                ),
              ),
              if (i < 3) const SizedBox(width: 4),
            ],
          ],
        ),
        const SizedBox(height: 16),
        const Text(
          'Confirmer le mot de passe',
          style: TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.bold,
            color: AppColors.textDark,
          ),
        ),
        const SizedBox(height: 6),
        TextField(
          key: const Key('register_confirm_password'),
          controller: widget.confirmController,
          obscureText: _obscureConfirm,
          decoration: _inputDecoration(
            obscure: _obscureConfirm,
            onToggle: () => setState(() => _obscureConfirm = !_obscureConfirm),
            hint: '••••••••',
          ),
        ),
        const SizedBox(height: 28),
        ElevatedButton(
          key: const Key('register_step2_continue'),
          onPressed: widget.isLoading ? null : widget.onContinue,
          style: ElevatedButton.styleFrom(
            backgroundColor: AppColors.primary,
            foregroundColor: Colors.white,
            padding: const EdgeInsets.symmetric(vertical: 14),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
            ),
            elevation: 0,
          ),
          child: widget.isLoading
              ? const SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(
                    color: Colors.white,
                    strokeWidth: 2,
                  ),
                )
              : const Text(
                  'Continuer',
                  style: TextStyle(fontSize: 15, fontWeight: FontWeight.bold),
                ),
        ),
      ],
    );
  }
}
