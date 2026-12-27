import 'package:flutter/material.dart';
import '../services/secure_storage_service.dart';
import '../theme/app_theme.dart';

class _OnboardingTip {
  final String title;
  final String description;
  final IconData icon;
  final Color color;
  final Color bgColor;

  const _OnboardingTip({
    required this.title,
    required this.description,
    required this.icon,
    required this.color,
    required this.bgColor,
  });
}

class OnboardingTipsModal extends StatefulWidget {
  final VoidCallback? onCompleted;

  const OnboardingTipsModal({super.key, this.onCompleted});

  static const _tips = <_OnboardingTip>[
    _OnboardingTip(
      title: 'Votre caisse au quotidien',
      description:
          'Enregistrez vos ventes, gérez vos clients et vos encaissements en quelques secondes, même hors connexion.',
      icon: Icons.shopping_cart_outlined,
      color: AppColors.primary,
      bgColor: AppColors.primaryLight,
    ),
    _OnboardingTip(
      title: 'Stock & alertes automatiques',
      description:
          'Ajoutez vos produits et catégories. TocManager vous alerte automatiquement dès qu’un article arrive en rupture.',
      icon: Icons.inventory_2_outlined,
      color: AppColors.success,
      bgColor: AppColors.successLight,
    ),
    _OnboardingTip(
      title: 'Suivez vos performances',
      description:
          'Consultez vos approvisionnements, dépenses et rapports financiers depuis la barre de navigation en bas.',
      icon: Icons.bar_chart_outlined,
      color: AppColors.purple,
      bgColor: AppColors.purpleLight,
    ),
    _OnboardingTip(
      title: 'Tout est modifiable',
      description:
          'Ouvrez le menu latéral pour accéder aux Paramètres et compléter votre boutique (pays, devise, adresse, PIN).',
      icon: Icons.settings_outlined,
      color: AppColors.warning,
      bgColor: AppColors.warningLight,
    ),
  ];

  static Future<void> showIfFirstTime(
    BuildContext context, {
    String? userId,
  }) async {
    final seen = await SecureStorageService.hasSeenOnboarding(userId: userId);
    if (seen || !context.mounted) return;
    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (_) => const OnboardingTipsModal(),
    );
    await SecureStorageService.markOnboardingSeen(userId: userId);
  }

  @override
  State<OnboardingTipsModal> createState() => _OnboardingTipsModalState();
}

class _OnboardingTipsModalState extends State<OnboardingTipsModal> {
  int _index = 0;

  void _finish() {
    widget.onCompleted?.call();
    Navigator.of(context).pop();
  }

  void _next() {
    if (_index < OnboardingTipsModal._tips.length - 1) {
      setState(() => _index++);
    } else {
      _finish();
    }
  }

  @override
  Widget build(BuildContext context) {
    final tip = OnboardingTipsModal._tips[_index];
    final isLast = _index == OnboardingTipsModal._tips.length - 1;

    return Dialog(
      backgroundColor: Colors.white,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(22)),
      insetPadding: const EdgeInsets.symmetric(horizontal: 24),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(
                key: const Key('onboarding_skip'),
                onPressed: _finish,
                child: const Text(
                  'Passer',
                  style: TextStyle(color: AppColors.textLight, fontSize: 13),
                ),
              ),
            ),
            Container(
              width: 68,
              height: 68,
              decoration: BoxDecoration(
                color: tip.bgColor,
                borderRadius: BorderRadius.circular(20),
              ),
              child: Icon(tip.icon, color: tip.color, size: 32),
            ),
            const SizedBox(height: 16),
            Text(
              tip.title,
              textAlign: TextAlign.center,
              style: const TextStyle(
                fontSize: 17,
                fontWeight: FontWeight.bold,
                color: AppColors.textDark,
              ),
            ),
            const SizedBox(height: 8),
            SizedBox(
              height: 58,
              child: Text(
                tip.description,
                textAlign: TextAlign.center,
                style: const TextStyle(
                  fontSize: 13,
                  color: AppColors.textMedium,
                  height: 1.45,
                ),
              ),
            ),
            const SizedBox(height: 14),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 0; i < OnboardingTipsModal._tips.length; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    width: i == _index ? 20 : 6,
                    height: 6,
                    decoration: BoxDecoration(
                      color: i == _index ? AppColors.primary : AppColors.divider,
                      borderRadius: BorderRadius.circular(99),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 20),
            SizedBox(
              width: double.infinity,
              child: ElevatedButton(
                key: const Key('onboarding_next'),
                onPressed: _next,
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.primary,
                  foregroundColor: Colors.white,
                  padding: const EdgeInsets.symmetric(vertical: 13),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                  elevation: 0,
                ),
                child: Text(
                  isLast ? 'Commencer' : 'Suivant',
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.bold,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
