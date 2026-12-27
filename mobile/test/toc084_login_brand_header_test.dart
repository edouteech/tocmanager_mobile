import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:tocmanager/providers/auth_provider.dart';
import 'package:tocmanager/screens/login_screen.dart';

void main() {
  testWidgets('LoginScreen displays full TocManager logo without Caisse or Authentification text', (tester) async {
    await tester.pumpWidget(
      ChangeNotifierProvider<AuthProvider>(
        create: (_) => AuthProvider(),
        child: const MaterialApp(home: LoginScreen()),
      ),
    );

    final logoFinder = find.byKey(const Key('login_brand_logo'));
    expect(logoFinder, findsOneWidget);
    final img = tester.widget<Image>(logoFinder);
    expect((img.image as AssetImage).assetName, 'assets/logo.png');

    expect(find.byIcon(Icons.store_outlined), findsNothing);
    expect(find.textContaining('Caisse'), findsNothing);
    expect(find.textContaining('Authentification'), findsNothing);
    expect(find.text('Se Connecter'), findsOneWidget);
  });
}
