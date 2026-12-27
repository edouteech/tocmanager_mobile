import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/auth_provider.dart';
import '../providers/settings_provider.dart';
import '../providers/tenant_provider.dart';
import '../services/registration_service.dart';
import 'register/register_step_boutique.dart';
import 'register/register_step_config.dart';
import 'register/register_step_password.dart';

class RegisterScreen extends StatefulWidget {
  final RegistrationService? registrationService;

  const RegisterScreen({super.key, this.registrationService});

  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  late final RegistrationService _registrationService;
  final _boutiqueController = TextEditingController();
  final _emailController = TextEditingController();
  final _passwordController = TextEditingController();
  final _confirmController = TextEditingController();
  final _magasinController =
      TextEditingController(text: RegistrationService.defaultMagasinName);
  final _phoneController = TextEditingController();

  int _step = 0;
  bool _showConfigForm = false;
  bool _isLoading = false;
  String? _errorMessage;
  String? _onboardingToken;
  String _selectedCountry = RegistrationService.defaultCountry;
  String _selectedCurrency = RegistrationService.defaultCurrency;

  @override
  void initState() {
    super.initState();
    _registrationService = widget.registrationService ?? RegistrationService();
  }

  @override
  void dispose() {
    _boutiqueController.dispose();
    _emailController.dispose();
    _passwordController.dispose();
    _confirmController.dispose();
    _magasinController.dispose();
    _phoneController.dispose();
    super.dispose();
  }

  void _handleBack() {
    if (_isLoading) return;
    if (_step > 0) {
      setState(() {
        _step--;
        _errorMessage = null;
      });
    } else if (Navigator.canPop(context)) {
      Navigator.of(context).pop();
    }
  }

  void _handleStep1() {
    final err = RegistrationService.validateBoutiqueAndEmail(
      boutiqueName: _boutiqueController.text,
      email: _emailController.text,
    );
    if (err != null) {
      setState(() => _errorMessage = err);
      return;
    }
    setState(() {
      _errorMessage = null;
      _step = 1;
    });
  }

  Future<void> _handleStep2() async {
    final err = RegistrationService.validatePasswordPair(
      password: _passwordController.text,
      confirmation: _confirmController.text,
    );
    if (err != null) {
      setState(() => _errorMessage = err);
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final token = await _registrationService.registerCredentials(
        boutiqueName: _boutiqueController.text,
        email: _emailController.text,
        password: _passwordController.text,
      );
      if (!mounted) return;
      setState(() {
        _onboardingToken = token;
        _step = 2;
        _showConfigForm = false;
        _isLoading = false;
      });
    } on RegistrationException catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = e.message;
        _isLoading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _errorMessage =
            'Impossible de joindre le serveur. Vérifiez votre connexion.';
        _isLoading = false;
      });
    }
  }

  Future<void> _handleProvision({required bool skippedConfiguration}) async {
    final token = _onboardingToken;
    if (token == null || token.isEmpty) {
      setState(() => _errorMessage = 'Session d’inscription expirée.');
      return;
    }

    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    final auth = context.read<AuthProvider>();
    final tenant = context.read<TenantProvider>();
    final settings = context.read<SettingsProvider>();
    try {
      final result = await _registrationService.provisionBoutique(
        onboardingToken: token,
        boutiqueName: _boutiqueController.text,
        skippedConfiguration: skippedConfiguration,
        country: _selectedCountry,
        currency: _selectedCurrency,
        magasinName: _magasinController.text,
        phone: _phoneController.text,
      );

      await tenant.initializeForUser(result.user);
      await settings.syncFromServer(
        fallbackName: _boutiqueController.text.trim(),
        fallbackCurrency: skippedConfiguration
            ? RegistrationService.defaultCurrency
            : _selectedCurrency,
        fallbackCountry: skippedConfiguration
            ? RegistrationService.defaultCountry
            : _selectedCountry,
        fallbackEmail: _emailController.text.trim().toLowerCase(),
      );
      await auth.checkInitialSession();

      if (mounted && Navigator.canPop(context)) {
        Navigator.of(context).popUntil((route) => route.isFirst);
      }
    } on RegistrationException catch (e) {
      if (!mounted) return;
      setState(() {
        _errorMessage = e.message;
        _isLoading = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _errorMessage =
            'Impossible de créer la boutique. Vérifiez votre connexion.';
        _isLoading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final titles = ['Créer un compte', 'Mot de passe', 'Votre boutique'];

    return Scaffold(
      backgroundColor: Colors.white,
      appBar: AppBar(
        title: Text(titles[_step]),
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          onPressed: _handleBack,
        ),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
          child: _step == 0
              ? RegisterStepBoutique(
                  boutiqueController: _boutiqueController,
                  emailController: _emailController,
                  errorMessage: _errorMessage,
                  onContinue: _handleStep1,
                )
              : _step == 1
                  ? RegisterStepPassword(
                      boutiqueName: _boutiqueController.text.trim(),
                      email: _emailController.text.trim(),
                      passwordController: _passwordController,
                      confirmController: _confirmController,
                      errorMessage: _errorMessage,
                      isLoading: _isLoading,
                      onContinue: _handleStep2,
                    )
                  : RegisterStepConfig(
                      showForm: _showConfigForm,
                      selectedCountry: _selectedCountry,
                      selectedCurrency: _selectedCurrency,
                      magasinController: _magasinController,
                      phoneController: _phoneController,
                      errorMessage: _errorMessage,
                      isLoading: _isLoading,
                      onExpandForm: () =>
                          setState(() => _showConfigForm = true),
                      onCountryChanged: (val) =>
                          setState(() => _selectedCountry = val),
                      onCurrencyChanged: (val) =>
                          setState(() => _selectedCurrency = val),
                      onSaveAndEnter: () =>
                          _handleProvision(skippedConfiguration: false),
                      onSkip: () =>
                          _handleProvision(skippedConfiguration: true),
                    ),
        ),
      ),
    );
  }
}
