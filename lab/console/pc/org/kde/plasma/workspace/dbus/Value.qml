// KDE's types for the values of a call begin with a small letter, which no file can do: screens.py writes DBus.Value.string(...) for new DBus.string(...).
pragma Singleton
import QtQuick

QtObject {
    function string(value: string): string { return value }
    function bool(value: bool): bool { return value }
    function uint32(value: int): int { return value }
}
