#include "endtask.h"
#include "words.h"

#include <KAuth/Action>
#include <KAuth/ExecuteJob>
#include <KWaylandExtras>

#include <QCoreApplication>
#include <QDBusConnection>
#include <QDBusMessage>
#include <QDBusPendingCall>
#include <QDBusPendingReply>
#include <QDir>
#include <QFile>
#include <QRegularExpression>

#include <csignal>
#include <limits>
#include <unistd.h>

// KDE's own program for this. System Monitor and KWin ask the same one, and it asks for the administrator's password
static const QString helper = QStringLiteral("org.kde.ksysguard.processlisthelper");
static const QString action = QStringLiteral("org.kde.ksysguard.processlisthelper.sendsignal");

static QString about(int process, const char *file)
{
    QFile from(QStringLiteral("/proc/%1/%2").arg(process).arg(QLatin1String(file)));
    return from.open(QIODevice::ReadOnly) ? QString::fromUtf8(from.readAll()) : QString();
}

bool EndTask::can(int process)
{
    using Expression = QRegularExpression;
    static const Expression unit(QStringLiteral("^0::/.*/user@(\\d+)\\.service/(app|user|background)\\.slice/(?:[^/]+\\.slice/)*([^/]+\\.(?:service|scope))(?:/|$)"), Expression::MultilineOption);
    static const Expression shared(QStringLiteral("^0::((?:/.*)?(?:/user-\\d+\\.slice/(?:session-[^/]+\\.scope|user@\\d+\\.service/(?:[^/]+\\.slice/)*[^/]+\\.(?:service|scope))|/system\\.slice/run-[^/]+\\.(?:service|scope)))(?:/|$)"), Expression::MultilineOption);
    static const Expression ofTheDesktop(QStringLiteral("^(?:plasma-(?!dolphin\\.)|tgos-|xdg-|dbus-broker|dbus\\.service|dbus-.*org\\.(?:freedesktop\\.impl\\.|kde\\.(?:kwalletd|secret|ksecret|kded|kiod|kioexecd|kssld|kmtpd|kpasswd|LogoutPrompt|KSplash|Shutdown|plasma)))"));
    static const Expression desktop(QStringLiteral("^(?:plasmashell|kwin_|Xwayland|kded|kiod|ksmserver|startplasma|plasma_|plasmalogin|sddm|org_kde_powerde|kactivitymanage|kglobalaccel|krunner|kaccess|ksecretd|kwalletd|ksplash|ksystemstats|kscreen|polkit-|xdg-|gmenudbusmenu|xembedsni|baloo|tgos-|end-task|systemd|\\(sd-pam|dbus-|at-spi|pipewire|wireplumber|ssh-agent|gpg-agent|login|sshd)"));
    const QString me = QString::number(getuid()), group = process > 1 ? about(process, "cgroup") : QString();
    const auto its = unit.match(group);
    if (its.hasMatch() && its.captured(1) == me && !ofTheDesktop.match(its.captured(3)).hasMatch() && (its.captured(2) != QLatin1String("background") || its.captured(3).startsWith(QLatin1String("plasma-dolphin.")))) {
        return true;
    }
    const QString place = shared.match(group).captured(1);
    if (place.isEmpty() || !place.contains(QStringLiteral("/user-%1.slice/").arg(me))) {
        return !place.isEmpty(); // the administrator's or another account's, with the password
    }
    // a unit of the desktop: not the program that it was made for, which came first, and nothing else of the desktop's own
    const auto began = [](int one) {
        return about(one, "stat").section(QLatin1Char(')'), -1).section(QLatin1Char(' '), 20, 20).toULongLong();
    };
    const QString name = about(process, "stat").section(QLatin1Char('('), 1).section(QLatin1Char(')'), 0, -2);
    if (name.isEmpty() || desktop.match(name).hasMatch()) {
        return false;
    }
    const auto when = began(process);
    const QStringList all = QDir(QStringLiteral("/proc")).entryList({QStringLiteral("[1-9]*")}, QDir::Dirs);
    return std::any_of(all.cbegin(), all.cend(), [&](const QString &other) {
        const int one = other.toInt();
        if (one == process || shared.match(about(one, "cgroup")).captured(1) != place) {
            return false;
        }
        const auto then = began(one);
        return then && (then < when || (then == when && one < process));
    });
}

EndTask::EndTask(const QList<int> &processes, const QString &name, QWindow *bar, QObject *parent)
    : QObject(parent)
    , m_processes(processes)
    , m_name(name)
    , m_bar(bar)
{
    connect(&m_helper, &QProcess::readyReadStandardOutput, this, &EndTask::read);
    connect(&m_helper, &QProcess::finished, this, [this](int code) {
        read();
        m_over = true;
        if (code == 3) {
            tell(Tgos::Word::NeedsPassword, -1);
        } else if (code) {
            tell(Tgos::Word::NotEnded, 0);
        }
        m_done = !code;
        leave();
    });
    connect(&m_helper, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) { // then it never finishes
            tell(Tgos::Word::NotEnded, 0);
            m_over = true;
            leave();
        }
    });
}

EndTask::~EndTask()
{
    m_helper.disconnect(this); // it ends with this one, and would still tell it so
    if (m_asks) {
        nextQuestion();
    }
}

void EndTask::start(const QList<int> &others)
{
    const auto list = [](const QList<int> &numbers) {
        QStringList out;
        for (const int number : numbers) {
            out << QString::number(number);
        }
        return out.join(QLatin1Char(','));
    };
    m_helper.start(QStringLiteral("/usr/libexec/tgos/end-task"), {list(m_processes), list(others)});
}

QList<int> EndTask::processes() const
{
    return m_processes;
}

void EndTask::again()
{
    if (m_told >= 0) { // else a question is open, or it has just begun
        tell(Tgos::Word(m_told), 0);
        Q_EMIT held();
    }
}

void EndTask::read()
{
    while (m_helper.canReadLine()) {
        QStringList words = QString::fromLatin1(m_helper.readLine()).split(QLatin1Char(' '), Qt::SkipEmptyParts);
        const QString first = words.isEmpty() ? QString() : words.takeFirst().trimmed();
        if (first == QLatin1String("password")) {
            askForPassword(words);
        } else if (first == QLatin1String("held")) {
            Q_EMIT held();
        } else if (first == QLatin1String("waiting")) {
            tell(Tgos::Word::StillClosing, 0);
        } else if (first == QLatin1String("stuck")) {
            tell(Tgos::Word::NotEnded, 0);
        }
    }
}

// One question at a time, for all bars together: KAuth gives an answer to everyone who waits for one to the same action, so the yes for one program would count for another one, too
static bool asking = false;
static QList<std::pair<QPointer<EndTask>, QStringList>> waiting;

void EndTask::nextQuestion()
{
    asking = false;
    while (!asking && !waiting.isEmpty()) {
        const auto [task, processes] = waiting.takeFirst();
        if (task) {
            task->askForPassword(processes);
        }
    }
}

void EndTask::askForPassword(const QStringList &processes)
{
    if (asking) {
        waiting.append({this, processes});
        return;
    }
    asking = m_asks = true;
    // The question is another program's window, and KWin puts it behind the others without a token. KAuth would get one by itself, but only for an ordinary window, which the bar is not
    KWaylandExtras::xdgActivationToken(m_bar, KWaylandExtras::lastInputSerial(m_bar), QString()).then(this, [this, processes](const QString &token) {
        auto message = QDBusMessage::createMethodCall(QStringLiteral("org.kde.polkit-kde-authentication-agent-1"), QStringLiteral("/org/kde/Polkit1AuthAgent"), QStringLiteral("org.kde.Polkit1AuthAgent"), QStringLiteral("setActivationTokenForAction"));
        message << action << token;
        message.setAutoStartService(false);
        auto agent = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message, 2000), this);
        connect(agent, &QDBusPendingCallWatcher::finished, this, [this, processes, agent] {
            agent->deleteLater();
            // KAuth waits until the program has started, and the bar would stand still meanwhile
            auto start = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.DBus"), QStringLiteral("/org/freedesktop/DBus"), QStringLiteral("org.freedesktop.DBus"), QStringLiteral("StartServiceByName"));
            start << helper << 0u;
            auto started = new QDBusPendingCallWatcher(QDBusConnection::systemBus().asyncCall(start), this);
            connect(started, &QDBusPendingCallWatcher::finished, this, [this, processes, started] {
                started->deleteLater();
                tellToEnd(processes);
            });
        });
    });
}

void EndTask::tellToEnd(const QStringList &processes)
{
    // a program chooses its name itself, and the question must not become a longer or another one by it (KI-415)
    static const QRegularExpression odd(QStringLiteral("[<>&\\p{C}]"));
    QString name = QString(m_name).replace(odd, QStringLiteral(" ")).simplified();
    if (name.size() > 60) {
        name = name.left(59) + QChar(0x2026);
    }
    KAuth::Action end(action);
    end.setHelperId(helper);
    end.setDetailsV2({{KAuth::Action::AuthDetail::DetailMessage, Tgos::word(Tgos::Word::NeedsPassword).arg(name).section(QLatin1Char('\n'), 0, 0)}});
    for (int i = 0; i < processes.size(); ++i) {
        end.addArgument(QStringLiteral("pid%1").arg(i), processes.at(i).toLongLong());
    }
    end.addArgument(QStringLiteral("pidcount"), int(processes.size()));
    end.addArgument(QStringLiteral("signal"), SIGKILL);
    end.setTimeout(std::numeric_limits<int>::max()); // else the bus gives up after 25 seconds, while somebody still types
    KAuth::ExecuteJob *job = end.execute();
    connect(job, &KJob::result, this, [this, job] {
        m_helper.write(job->error() ? "no\n" : "yes\n"); // of one that has ended by itself meanwhile, KDE's program tells no error
    });
    connect(job, &KJob::result, qApp, &EndTask::nextQuestion, Qt::QueuedConnection); // the question stays when the bar goes
    m_asks = false;
    job->start();
}

void EndTask::tell(Tgos::Word which, int milliseconds)
{
    m_told = int(which);
    ++m_open;
    const QString text = Tgos::word(which).arg(m_name);
    auto message = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.Notifications"), QStringLiteral("/org/freedesktop/Notifications"), QStringLiteral("org.freedesktop.Notifications"), QStringLiteral("Notify"));
    message << QStringLiteral("TGOS") << m_notice << (which == Tgos::Word::StillClosing ? QStringLiteral("process-stop") : QStringLiteral("dialog-warning")) << text.section(QLatin1Char('\n'), 0, 0) << text.section(QLatin1Char('\n'), 1)
            << QStringList() << QVariantMap{{QStringLiteral("desktop-entry"), QStringLiteral("org.tgos.Dashboard")}} << milliseconds;
    auto told = new QDBusPendingCallWatcher(QDBusConnection::sessionBus().asyncCall(message), this);
    connect(told, &QDBusPendingCallWatcher::finished, this, [this, told] {
        told->deleteLater();
        const QDBusPendingReply<uint> number = *told;
        if (!number.isError()) {
            m_notice = number.value();
        }
        --m_open;
        leave();
    });
}

void EndTask::leave()
{
    if (!m_over || m_open) {
        return;
    }
    if (m_done && m_notice) { // the program is gone, and with it what the notice says
        auto message = QDBusMessage::createMethodCall(QStringLiteral("org.freedesktop.Notifications"), QStringLiteral("/org/freedesktop/Notifications"), QStringLiteral("org.freedesktop.Notifications"), QStringLiteral("CloseNotification"));
        message << m_notice;
        QDBusConnection::sessionBus().asyncCall(message);
    }
    deleteLater();
}
