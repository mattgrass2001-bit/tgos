// Shortcuts as Windows has them: "NAME - Shortcut", beside the thing itself or on the desktop.
//
// A shortcut to a folder or a document is a link of the file system. Every program follows it: the file windows of all programs, a browser that uploads it, a drop on it.
// What runs, and what looks for its neighbors by its own path (a Windows program its .dll files, a web page its pictures, a .cue its .bin), would look on the desktop then.
// For those a shortcut is a starter, a .desktop file that opens the real path. So is one on a drive whose file system has no links (FAT, NTFS).
#pragma once

#include <QList>
#include <QSet>
#include <QString>
#include <QUrl>

#include <functional>

class KFileItem;
class QWidget;

namespace Tgos
{
using Done = std::function<void(bool)>;

//! shortcuts to all of TARGETS in FOLDER, each with a name that is free there. What goes wrong is said in a window
void makeShortcuts(const QList<QUrl> &targets, const QString &folder, QWidget *window, const Done &done = {});

//! where a shortcut leads to: a link of the file system, or a starter of ours. Empty for everything else
QString targetOf(const QString &path);

//! an .exe or .dll
bool isWindowsProgram(const KFileItem &item);

//! the icon of a plugged-in drive, which goes when the drive does: a copy of it would stay and lead nowhere
//! whether LAUNCHER, a line in the settings of the bar's buttons, is the program that the start menu calls ID ("applications:org.kde.dolphin.desktop")
bool isLauncherOf(const QString &launcher, const QString &id);

bool isDrive(const KFileItem &item);

//! a place where files can be made
bool takesFiles(const QString &folder);

//! a word on the screen, as with the volume: an answer to a press whose result is behind a window
void say(const QString &icon, const QString &text);

//! a shortcut on the desktop to a program of the start menu, whose entry is ENTRY. Not TRUSTED: KDE asks before it starts the copy, as it would ask about the entry
void makeProgramShortcut(const QString &entry, bool trusted, const Done &done);

//! a shortcut on the desktop to a game: OPEN is its address, or "app:NAME" with the launcher that has it, and PICTURE the file of its cover or empty
void makeGameShortcut(const QString &name, const QString &open, const QString &picture, const Done &done);

//! NAME with ENDING, or with (2), (3), ... before the ending as long as FOLDER has it
QString freeName(const QString &folder, QString name, const QString &ending, QSet<QString> *taken = nullptr);
}
