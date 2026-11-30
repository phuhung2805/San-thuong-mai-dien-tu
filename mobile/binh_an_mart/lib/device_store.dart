import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api_client.dart';
import 'models.dart';

class DeviceStore {
  late final _preferences = SharedPreferencesAsync();
  final _secure = const FlutterSecureStorage();

  Future<Uri?> readServer() async {
    final address = await _preferences.getString('server_address');
    return address == null ? null : parseServerAddress(address);
  }

  Future<void> saveServer(Uri server) =>
      _preferences.setString('server_address', server.toString());

  String _recentAddressesKey(Uri server, int buyerId) =>
      'checkout_recent_addresses:$server:$buyerId';

  Future<List<String>> readRecentAddresses(Uri server, int buyerId) async =>
      await _preferences.getStringList(_recentAddressesKey(server, buyerId)) ??
      [];

  Future<void> saveRecentAddress(
    Uri server,
    int buyerId,
    String address,
  ) async {
    final previous = await readRecentAddresses(server, buyerId);
    final recent = {address, ...previous}.take(3).toList();
    await _preferences.setStringList(
      _recentAddressesKey(server, buyerId),
      recent,
    );
  }

  Future<DriverSession?> readSession(Uri server) async {
    final saved = await _secure.read(key: 'mart_session');
    if (saved == null) return null;
    try {
      final json = jsonDecode(saved) as Map<String, dynamic>;
      if (json['server'] != server.toString()) return null;
      final session = DriverSession.fromJson(json);
      return const ['Buyer', 'Shop', 'Shipper'].contains(session.role)
          ? session
          : null;
    } on FormatException {
      return null;
    } on TypeError {
      return null;
    }
  }

  Future<void> saveSession(Uri server, DriverSession session) => _secure.write(
    key: 'mart_session',
    value: jsonEncode({'server': server.toString(), ...session.toJson()}),
  );

  Future<void> clearSession() => _secure.delete(key: 'mart_session');
}
