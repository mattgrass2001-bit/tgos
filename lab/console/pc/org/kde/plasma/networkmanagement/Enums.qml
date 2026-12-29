import QtQuick

QtObject {
    enum ConnectionStatus { UnknownState, Activating, Activated, Deactivating, Deactivated }
    enum ConnectionType { UnknownConnectionType, Adsl, Bluetooth, Bond, Bridge, Cdma, Gsm, Infiniband, OLPCMesh, Pppoe, Vlan, Vpn, Wimax, Wired, Wireless }
    enum SecurityType { UnknownSecurity, NoneSecurity, StaticWep, DynamicWep, Leap, WpaPsk, WpaEap, Wpa2Psk, Wpa2Eap, SAE, Wpa3SuiteB192, OWE }
}
