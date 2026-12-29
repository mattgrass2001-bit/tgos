#include "shortcut.h"
#include "words.h"

#include <KApplicationTrader>
#include <KConfig>
#include <KConfigGroup>
#include <KDesktopFile>
#include <KFileItem>
#include <KIO/CopyJob>
#include <KIO/FileUndoManager>
#include <KIO/JobUiDelegateFactory>
#include <KIO/PreviewJob>
#include <KIO/StoredTransferJob>
#include <KJobUiDelegate>
#include <KJobWidgets>
#include <KService>

#include <QCryptographicHash>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDir>
#include <QFileInfo>
#include <QIcon>
#include <QImage>
#include <QMimeDatabase>
#include <QPainter>
#include <QPainterPath>
#include <QPixmap>
#include <QPointer>
#include <QSet>
#include <QStandardPaths>
#include <QStorageInfo>
#include <QTemporaryFile>
#include <QWidget>

#include <memory>

namespace Tgos
{
static const QString TargetKey = QStringLiteral("X-TGOS-Target");

void say(const QString &icon, const QString &text)
{
    auto message = QDBusMessage::createMethodCall(QStringLiteral("org.kde.plasmashell"), QStringLiteral("/org/kde/osdService"), QStringLiteral("org.kde.osdService"), QStringLiteral("showText"));
    message << icon << text;
    message.setAutoStartService(false);
    QDBusConnection::sessionBus().asyncCall(message);
}

bool takesFiles(const QString &folder)
{
    const QFileInfo info(folder);
    return info.isDir() && info.isWritable();
}

QString targetOf(const QString &path)
{
    const QFileInfo info(path);
    if (info.isSymLink()) {
        return info.symLinkTarget();
    }
    if (path.endsWith(QLatin1String(".desktop")) && info.isFile() && info.size() < 64 * 1024) {
        const QUrl target(KDesktopFile(path).desktopGroup().readEntry(TargetKey));
        return target.isLocalFile() ? target.toLocalFile() : QString();
    }
    return {};
}

//! the same file has several names: the start menu writes "applications:/its/path", and the bar an address in which blanks and accents stand as they are after a new start
static QUrl addressOf(const QString &name)
{
    const QUrl url(name);
    return url.scheme() == QLatin1String("applications") && url.path().startsWith(QLatin1Char('/')) ? QUrl::fromLocalFile(url.path()) : url;
}

bool isLauncherOf(const QString &launcher, const QString &id)
{
    const QString plain = launcher.section(QLatin1Char('\n'), -1); // the ids of the activities it is for stand in lines before it
    const auto standard = [&id](const QString &type) {
        const KService::Ptr service = KApplicationTrader::preferredService(type);
        return service && id == QLatin1String("applications:") + service->storageId();
    };
    return !id.isEmpty()
        && (plain == id || (addressOf(id).isValid() && addressOf(plain) == addressOf(id)) || (plain == QLatin1String("preferred://filemanager") && standard(QStringLiteral("inode/directory")))
            || (plain == QLatin1String("preferred://browser") && standard(QStringLiteral("x-scheme-handler/https"))));
}

bool isDrive(const KFileItem &item)
{
    const QString path = item.isDesktopFile() ? item.mostLocalUrl().toLocalFile() : QString();
    return !path.isEmpty() && QFileInfo(path).size() < 64 * 1024 && KDesktopFile(path).desktopGroup().hasKey(QStringLiteral("X-TGOS-Drive"));
}

static bool isThere(const QString &path)
{
    const QFileInfo info(path);
    return info.exists() || info.isSymLink(); // a link that leads nowhere has its name too
}

QString freeName(const QString &folder, QString name, const QString &ending, QSet<QString> *taken)
{
    constexpr int Longest = 250; // bytes. File systems take 255, and KDE writes NAME.part first
    name.replace(QLatin1Char('/'), QLatin1Char('-'));
    while (name.startsWith(QLatin1Char('.'))) { // nobody would see it: ".hack//G.U." is a game
        name.remove(0, 1);
    }
    name = name.isEmpty() ? QStringLiteral("Shortcut") : name;
    for (int number = 1;; ++number) {
        const QString rest = (number > 1 ? QStringLiteral(" (%1)").arg(number) : QString()) + ending;
        while (QFile::encodeName(name + rest).size() > Longest && name.size() > 1) {
            name.chop(name.at(name.size() - 1).isLowSurrogate() ? 2 : 1);
        }
        const QString path = folder + QLatin1Char('/') + name + rest;
        if (!isThere(path) && !(taken && taken->contains(path))) {
            if (taken) {
                taken->insert(path);
            }
            return path;
        }
    }
}

static QString quoted(const QString &word)
{
    QString out = QStringLiteral("\"");
    for (const QChar c : word) {
        if (QStringLiteral("\"\\`$").contains(c)) {
            out += QLatin1Char('\\');
        }
        out += c == QLatin1Char('%') ? QStringLiteral("%%") : QString(c);
    }
    return out + QLatin1Char('"');
}

static const char *const Runs = "kioclient exec "; // what a double click does, with the question that KDE has for it
static const char *const Opens = "kde-open "; // refuses everything that can run, an .exe too

//! the text of a starter. Not Exec=/the/program: KDE looks for it under its name with "%%" for a "%". Not Type=Link: Files takes its address for a folder
static QByteArray starter(const QString &name, const QString &icon, const QUrl &target, const char *how, const QString &what = QString())
{
    QTemporaryFile file;
    if (!file.open()) {
        return {};
    }
    {
        const QString address = target.toString(QUrl::FullyEncoded);
        KConfig config(file.fileName(), KConfig::SimpleConfig);
        KConfigGroup group = config.group(QStringLiteral("Desktop Entry"));
        group.writeEntry("Type", "Application");
        group.writeEntry("Name", name);
        group.writeEntry("Icon", icon);
        group.writeEntry("Exec", QString(QLatin1String(how) + quoted(what.isEmpty() ? address : what)));
        group.writeEntry("X-KDE-AliasFor", "org.tgos.shortcut"); // KDE names the systemd unit after it, else after the file, and 20 Japanese letters make that too long
        group.writeEntry(TargetKey, address);
        if (!config.syncNow()) {
            return {};
        }
    }
    QFile written(file.fileName()); // KConfig has put another file in its place
    return written.open(QIODevice::ReadOnly) ? written.readAll() : QByteArray();
}

static bool runs(const KFileItem &item)
{
    const QMimeType type = QMimeDatabase().mimeTypeForName(item.mimetype());
    return !item.isDir() && !item.isDesktopFile() && type.inherits(QStringLiteral("application/x-executable")) && item.isExecutable();
}

bool isWindowsProgram(const KFileItem &item)
{
    const QMimeType type = QMimeDatabase().mimeTypeForName(item.mimetype());
    return !item.isDir()
        && (type.inherits(QStringLiteral("application/x-ms-dos-executable")) || type.inherits(QStringLiteral("application/x-msdownload"))
            || type.inherits(QStringLiteral("application/vnd.microsoft.portable-executable")));
}

//! a text that a drive has marked as a program, as NTFS and exFAT do with every file: without "#!" it cannot start
static bool isOnlyText(const KFileItem &item)
{
    const QString type = item.mimetype();
    QFile file(item.localPath());
    return !item.isDir() && (type.startsWith(QLatin1String("text/")) || QMimeDatabase().mimeTypeForName(type).inherits(QStringLiteral("text/plain"))) && file.open(QIODevice::ReadOnly)
        && file.read(2) != "#!";
}

static bool looksBesideItself(const KFileItem &item)
{
    if (item.isDir()) {
        return false;
    }
    if (runs(item)) {
        return true;
    }
    const QMimeType type = QMimeDatabase().mimeTypeForName(item.mimetype());
    for (const char *kind : {"application/x-ms-dos-executable", "application/x-msdownload", "application/vnd.microsoft.portable-executable", "application/x-msi", "application/x-bat",
                             "application/x-ms-shortcut", "text/html", "application/xhtml+xml", "application/x-cue", "audio/x-mpegurl", "application/vnd.apple.mpegurl",
                             "audio/x-scpls", "application/xspf+xml", "application/x-executable", "application/x-shellscript", "text/x-python", "text/javascript"}) {
        if (type.inherits(QLatin1String(kind))) {
            return true;
        }
    }
    return false;
}

static bool hasLinks(const QString &folder)
{
    const QByteArray type = QStorageInfo(folder).fileSystemType();
    for (const char *without : {"vfat", "msdos", "exfat", "ntfs", "ntfs3", "fuseblk", "cifs", "smb3"}) {
        if (type == without) {
            return false;
        }
    }
    return true;
}

namespace
{
//! one press: several jobs, one answer
struct Round {
    explicit Round(const Done &d)
        : done(d)
    {
    }
    ~Round()
    {
        if (done) {
            done(good);
        }
    }
    Done done;
    QSet<QString> taken; // names that this round has given out and whose files are still on their way
    bool good = true;
};
using RoundPtr = std::shared_ptr<Round>;
}

static void watch(KJob *job, QWidget *window, const RoundPtr &round)
{
    KJobWidgets::setWindow(job, window);
    job->setUiDelegate(KIO::createDefaultJobUiDelegate(KJobUiDelegate::AutoHandlingEnabled, window));
    QObject::connect(job, &KJob::result, job, [round](KJob *finished) {
        round->good = round->good && !finished->error();
    });
}

static void put(const QByteArray &text, const QString &path, bool trusted, QWidget *window, const RoundPtr &round)
{
    const QUrl url = QUrl::fromLocalFile(path);
    KIO::StoredTransferJob *job = KIO::storedPut(text, url, trusted ? 0755 : 0644, KIO::HideProgressInfo); // KDE asks before it starts what a file without x names
    KIO::FileUndoManager::self()->recordJob(KIO::FileUndoManager::Put, {}, url, job);
    watch(job, window, round);
}

//! an entry of the start menu under another name: KDE takes the file's name for the program's address on the bus, and "org.kde.kwrite (2)" is none
static QByteArray copyOf(QFile &entry)
{
    QByteArrayList lines = entry.read(1024 * 1024).split('\n');
    const bool hasCommand = std::any_of(lines.cbegin(), lines.cend(), [](const QByteArray &line) { return line.startsWith("Exec"); });
    for (QByteArray &line : lines) {
        if (hasCommand && line.startsWith("DBusActivatable")) {
            line = "DBusActivatable=false";
        }
    }
    return lines.join('\n');
}

//! the sign of its kind, by a name that the look has: KDE shows another file's sign for one that it does not find
static QString signOf(const KFileItem &item)
{
    const QMimeType type = QMimeDatabase().mimeTypeForName(item.mimetype());
    if (!item.isLocalFile() && type.isDefault() && (item.isDir() || item.permissions() == KFileItem::Unknown)) {
        return QStringLiteral("folder-remote"); // a name on a server that says nothing
    }
    const QString generic = type.genericIconName();
    for (const QString &name : {item.iconName(), generic}) {
        if (QIcon::hasThemeIcon(name)) {
            return name;
        }
    }
    return isWindowsProgram(item) ? QStringLiteral("application-x-executable") : QStringLiteral("unknown");
}

//! a file for Icon=, named after what it belongs to, so that a second shortcut to the same thing takes the same one
static QString keep(const QPixmap &picture, const QString &of)
{
    const QString folder = QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) + QLatin1String("/icons/tgos");
    const QString path = folder + QLatin1Char('/') + QString::fromLatin1(QCryptographicHash::hash(of.toUtf8(), QCryptographicHash::Sha256).toHex().left(24)) + QLatin1String(".png");
    return QDir().mkpath(folder) && picture.save(path, "PNG") ? path : QString();
}

//! the picture that a program carries in itself, as a file for Icon=. Without one: the sign of its kind
static void withIcon(const KFileItem &item, const std::function<void(const QString &)> &next)
{
    if (!item.isLocalFile() || item.isDir()) {
        next(signOf(item));
        return;
    }
    static const QStringList readers{QStringLiteral("windowsexethumbnail"), QStringLiteral("windowsimagethumbnail"), QStringLiteral("appimagethumbnail")};
    auto icon = std::make_shared<QString>(signOf(item));
    KIO::PreviewJob *job = KIO::filePreview({item}, QSize(256, 256), &readers);
    job->setScaleType(KIO::PreviewJob::Unscaled);
    job->setIgnoreMaximumSize(true);
    QObject::connect(job, &KIO::PreviewJob::gotPreview, job, [icon](const KFileItem &of, const QPixmap &picture) {
        if (const QString path = keep(picture, of.localPath()); !path.isEmpty()) {
            *icon = path;
        }
    });
    QObject::connect(job, &KJob::result, job, [icon, next] {
        next(*icon);
    });
}

//! a link that can be undone
static void link(const QString &from, const QString &to, QWidget *window, const RoundPtr &round)
{
    KIO::CopyJob *job = KIO::linkAs(QUrl::fromLocalFile(from), QUrl::fromLocalFile(to), KIO::HideProgressInfo);
    KIO::FileUndoManager::self()->recordCopyJob(job);
    watch(job, window, round);
}

static void makeShortcut(const QUrl &target, const QString &folder, QWidget *window, const RoundPtr &round)
{
    KFileItem item(target);
    item.setDelayedMimeTypes(false);
    const QUrl real = item.mostLocalUrl(); // desktop:/ is a folder too
    const QString path = real.isLocalFile() ? real.toLocalFile() : QString();
    const QFileInfo info(path);
    const QString ending = QStringLiteral(".desktop");

    // a shortcut to a shortcut leads to the same place, and an entry of the menu is one already
    if (!path.isEmpty() && !info.isDir() && !info.isSymLink() && item.isDesktopFile()) {
        const QString to = freeName(folder, path.endsWith(ending) ? info.completeBaseName() : info.fileName(), ending, &round->taken);
        QFile file(path);
        if (file.open(QIODevice::ReadOnly)) {
            put(copyOf(file), to, KDesktopFile::isAuthorizedDesktopFile(path), window, round); // one that KDE asks about is asked about in the copy too
        } else {
            round->good = false;
        }
        return;
    }
    const bool isLink = !path.isEmpty() && info.isSymLink();
    const QString whole = path.isEmpty() ? target.fileName() : info.fileName();
    const QString suffix = item.isDir() || path.isEmpty() ? QString() : QMimeDatabase().suffixForFileName(whole);
    const QString last = suffix.isEmpty() ? QString() : whole.right(suffix.size() + 1);
    const QString base = whole.isEmpty() ? target.toDisplayString(QUrl::PreferLocalFile) : whole.chopped(last.size());
    const QString name = isLink ? base : word(Word::ShortcutName).replace(QLatin1String("%1"), base);

    if (!path.isEmpty() && (item.isDir() || !looksBesideItself(item)) && hasLinks(folder)) {
        link(isLink && info.exists() ? info.symLinkTarget() : path, freeName(folder, name, last, &round->taken), window, round);
        return;
    }

    const char *how = isOnlyText(item) ? Opens : Runs;
    withIcon(item, [=, window = QPointer(window)](const QString &icon) {
        const QByteArray text = starter(name, icon, path.isEmpty() ? target : real, how);
        if (text.isEmpty()) {
            round->good = false;
            return;
        }
        put(text, freeName(folder, name, ending, &round->taken), true, window, round);
    });
}

void makeShortcuts(const QList<QUrl> &targets, const QString &folder, QWidget *window, const Done &done)
{
    const auto round = std::make_shared<Round>(done);
    for (const QUrl &target : targets) {
        makeShortcut(target, folder, window, round);
    }
}

void makeProgramShortcut(const QString &entry, bool trusted, const Done &done)
{
    const auto round = std::make_shared<Round>(done);
    const QString desktop = QStandardPaths::writableLocation(QStandardPaths::DesktopLocation);
    QFile file(entry);
    if (!takesFiles(desktop) || !file.open(QIODevice::ReadOnly)) {
        round->good = false;
        return;
    }
    // a copy, and not a link: KDE's desktop would give a link's new name to the program in the start menu, too
    put(copyOf(file), freeName(desktop, QFileInfo(entry).completeBaseName(), QStringLiteral(".desktop"), &round->taken), trusted, nullptr, round);
}

void makeGameShortcut(const QString &name, const QString &open, const QString &picture, const Done &done)
{
    const auto round = std::make_shared<Round>(done);
    const QString desktop = QStandardPaths::writableLocation(QStandardPaths::DesktopLocation);
    // Steam's upright cover, when it is there: a square out of it has more of the picture than one out of the wide banner that the start menu shows
    QImage cover(QFileInfo(picture).absolutePath() + QLatin1String("/library_600x900.jpg"));
    if (cover.isNull()) {
        cover.load(picture);
    }
    QString icon = QStringLiteral("applications-games");
    if (!cover.isNull()) {
        constexpr int Side = 256;
        const int side = std::min(cover.width(), cover.height());
        QPixmap square(Side, Side);
        square.fill(Qt::transparent);
        {
            QPainter painter(&square);
            painter.setRenderHints(QPainter::Antialiasing | QPainter::SmoothPixmapTransform);
            QPainterPath shape;
            shape.addRoundedRect(QRectF(0, 0, Side, Side), Side * 0.2, Side * 0.2);
            painter.setClipPath(shape);
            painter.drawImage(0, 0, cover.copy((cover.width() - side) / 2, (cover.height() - side) / 2, side, side).scaled(Side, Side, Qt::IgnoreAspectRatio, Qt::SmoothTransformation));
        }
        const QString kept = keep(square, open);
        icon = kept.isEmpty() ? icon : kept;
    }
    const QString mark = QStringLiteral("app:"), program = open.startsWith(mark) ? open.mid(mark.size()) : QString();
    const QByteArray text = starter(name, icon, QUrl(open), program.isEmpty() ? Runs : "kstart --application ", program);
    if (text.isEmpty() || !takesFiles(desktop)) {
        round->good = false;
        return;
    }
    put(text, freeName(desktop, name, QStringLiteral(".desktop"), &round->taken), true, nullptr, round);
}
}
