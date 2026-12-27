import 'package:flutter/material.dart';
import '../../theme/app_theme.dart';

class RegisterStepperHeader extends StatelessWidget {
  final int currentStep;
  final int totalSteps;

  const RegisterStepperHeader({
    super.key,
    required this.currentStep,
    this.totalSteps = 3,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        for (var i = 0; i < totalSteps; i++) ...[
          Expanded(
            child: Container(
              height: 4,
              decoration: BoxDecoration(
                color: i <= currentStep ? AppColors.primary : AppColors.divider,
                borderRadius: BorderRadius.circular(99),
              ),
            ),
          ),
          if (i < totalSteps - 1) const SizedBox(width: 6),
        ],
        const SizedBox(width: 10),
        Text(
          '${currentStep + 1}/$totalSteps',
          style: const TextStyle(
            fontSize: 12,
            fontWeight: FontWeight.bold,
            color: AppColors.primary,
          ),
        ),
      ],
    );
  }
}

class RegisterErrorBanner extends StatelessWidget {
  final String message;

  const RegisterErrorBanner({super.key, required this.message});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      margin: const EdgeInsets.only(bottom: 16),
      decoration: BoxDecoration(
        color: AppColors.dangerLight,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.danger.withAlpha(50)),
      ),
      child: Row(
        children: [
          const Icon(Icons.error_outline, color: AppColors.danger, size: 20),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              message,
              style: const TextStyle(color: AppColors.danger, fontSize: 12),
            ),
          ),
        ],
      ),
    );
  }
}
