// The words of the right-click menus that KDE's own translations do not have, in the languages of the start menu (words.js).
#pragma once

#include <QObject>
#include <QString>

namespace Tgos
{
Q_NAMESPACE
enum class Word {
    Open, OpenLocation, SendTo, SendDesktop, SendZip, SendBluetooth, CopyPath, CreateShortcut, PasteShortcut, Pin, Unpin, Refresh, View,
    ShortcutName, // %1 is the name of what it leads to
    ShortcutMade,
    CopiedTo, // %1 is a folder or a drive
    DesktopShortcut, Uninstall, ShowIcons, ShowDesktop, TaskbarSettings, ShutDown, Search, Run, PinBar, UnpinBar, EndTask,
    NotEnded, NeedsPassword, StillClosing, // %1 is the program. The title of a notice and its text. The question for the password has the title of NeedsPassword, too
};
Q_ENUM_NS(Word)

QString word(Word which);
}
