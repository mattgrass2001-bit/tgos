// Sleep, restart and off, from KDE's own part for it.
import org.kde.plasma.private.sessions

SessionManagement {
    readonly property int skip: SessionManagement.Skip       // for restart and off: we have asked already, and KDE's own question needs a mouse
}
