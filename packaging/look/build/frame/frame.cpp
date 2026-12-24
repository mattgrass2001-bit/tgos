// The frame of TGOS's windows: round corners on all four sides, a thin edge, a soft shadow, the title at the start and plain signs for buttons.
//
// KWin loads it in place of KDE's Breeze frame (kwinrc, [org.kde.kdecoration2], library=org.tgos.frame) and goes back to Breeze when the file is missing. It draws the
// title bar and the shadow and nothing else: KWin itself cuts the corners of a window's content and draws the edge, as it does for Breeze. A window that fills the
// screen has no frame, so none of this runs for a full-screen game.
#include <KConfigGroup>
#include <KConfigWatcher>
#include <KDecoration3/DecoratedWindow>
#include <KDecoration3/Decoration>
#include <KDecoration3/DecorationButton>
#include <KDecoration3/DecorationSettings>
#include <KDecoration3/DecorationShadow>
#include <KDecoration3/ScaleHelpers>
#include <KPluginFactory>
#include <KSharedConfig>

#include <QFontInfo>
#include <QFontMetricsF>
#include <QGuiApplication>
#include <QPainter>
#include <QPainterPath>
#include <QTimer>
#include <QVariantAnimation>

#include <array>
#include <cmath>

using namespace KDecoration3;

namespace Tgos
{

// Sizes at the standard letters, in logical pixels: the measures of the whole look
constexpr qreal Corner = 12;            // of a window; packaging/look/draw/colors.py gives programs with a frame of their own the same one
constexpr qreal ButtonSize = 32;        // the part of a button that takes a press, with its ground
constexpr qreal ButtonCorner = 8;       // the window's corner minus the padding around the button
constexpr qreal ButtonGap = 2;
constexpr qreal ButtonPadding = 4;      // around the row of buttons
constexpr qreal TitlePadding = 16;      // beside the title
constexpr qreal Line = 1.75 * 16 / 24;  // the line of all signs, at 16 points
constexpr qreal StandardLetters = 13.3; // pixels of 10 points: with larger letters the whole bar grows
constexpr qreal ResizeReach = 8;        // how far outside the window its edge can still be taken
constexpr int ShortDuration = 100;      // Kirigami.Units.shortDuration at normal speed
constexpr qreal PressedSign = 0.92;     // a sign gets a little smaller while it is pressed

// How strong the ground of a button is, as in Press.qml
constexpr qreal GroundHovered = 0.075;
constexpr qreal GroundChecked = 0.12;
constexpr qreal GroundPressed = 0.17;
constexpr qreal EdgeStrength = 0.10; // of the line around a window

int animated(int duration)
{
    // read each time: 0 means that a person has turned motion off, and then nothing may be left of it
    const KConfigGroup kde(KSharedConfig::openConfig(QStringLiteral("kdeglobals")), QStringLiteral("KDE"));
    return qRound(duration * std::clamp(kde.readEntry("AnimationDurationFactor", 1.0), 0.0, 10.0));
}

QColor withAlpha(QColor color, qreal alpha)
{
    color.setAlphaF(color.alphaF() * alpha);
    return color;
}

class Frame;

class Button : public DecorationButton
{
    Q_OBJECT
public:
    Button(DecorationButtonType type, Frame *frame);
    void paint(QPainter *painter, const QRectF &repaintArea) override;
    // The geometry also takes the room up to the edge of the screen, so that a press in the very corner still counts; the ground is drawn inside the padding.
    void place(const QRectF &ground, const QMarginsF &reach);

private:
    qreal wantedGround() const;
    void answer();
    void drawSign(QPainter *painter, const QRectF &box, qreal line) const;

    QMarginsF m_reach;
    QVariantAnimation m_ground;
    qreal m_strength = 0;
    qreal m_push = 0; // 1 while pressed: the sign is a little smaller then
};

class Frame : public Decoration
{
    Q_OBJECT
public:
    explicit Frame(QObject *parent, const QVariantList &args);
    ~Frame() override;
    bool init() override;
    void paint(QPainter *painter, const QRectF &repaintArea) override;

    QColor ground() const;
    QColor text() const;
    QColor warning() const;
    qreal snap(qreal length) const { return snapToPixelGrid(length, window()->nextScale()); }

private:
    void recalculate();
    void createButtons();
    void placeButtons();
    void updateTitleBar();
    void updateShadow();
    qreal unit() const;
    qreal borderSize(bool bottom) const;
    bool square() const;

    QList<Button *> m_atStart, m_atEnd; // in the order in which the settings name them
    QTimer m_place;
    QVariantAnimation m_shadow;
};

// ---------------------------------------------------------------------------------------------------------------- shadow

// The shadow of the bar and of the pop-ups (packaging/look/draw/style.py), wider and a little lower. A window without the keyboard has a fainter one.
constexpr int ShadowWidth = 48;
constexpr int ShadowDown = 8;
constexpr qreal ShadowActive = 0.26;
constexpr qreal ShadowInactive = 0.14;
constexpr int ShadowSteps = 6; // from 0, a window without the keyboard, to this one, the window with it
std::array<std::shared_ptr<DecorationShadow>, ShadowSteps + 1> shadows; // shared by all windows, and by KWin's own store of pictures
int frames = 0;

std::shared_ptr<DecorationShadow> makeShadow(int step)
{
    constexpr int pad = ShadowWidth + ShadowDown;
    constexpr int box = 2 * (int(Corner) + ShadowWidth) + 1; // so large that the middle of each side is a straight piece, which KWin can stretch
    constexpr int size = box + 2 * pad;
    const qreal strength = ShadowInactive + (ShadowActive - ShadowInactive) * step / ShadowSteps;

    QImage image(size, size, QImage::Format_ARGB32_Premultiplied);
    for (int y = 0; y < size; ++y) {
        QRgb *line = reinterpret_cast<QRgb *>(image.scanLine(y));
        for (int x = 0; x < size; ++x) {
            // the distance to a rounded box in the middle, which stands a little lower than the window
            const qreal dx = std::max(0.0, std::abs(x - size / 2) - (box / 2.0 - Corner));
            const qreal dy = std::max(0.0, std::abs(y - size / 2 - ShadowDown) - (box / 2.0 - Corner));
            const qreal away = std::clamp((std::hypot(dx, dy) - Corner) / ShadowWidth, 0.0, 1.0);
            line[x] = qRgba(0, 0, 0, qRound(255 * strength * std::pow(1 - away, 2.4)));
        }
    }
    // nothing below the window itself: it may be translucent. The cut stands two pixels inside the window, which hides the seam at scales such as 125 %
    QPainter painter(&image);
    painter.setRenderHint(QPainter::Antialiasing);
    painter.setCompositionMode(QPainter::CompositionMode_DestinationOut);
    painter.setPen(Qt::NoPen);
    painter.setBrush(Qt::black);
    painter.drawRoundedRect(QRectF(pad, pad, box, box).adjusted(2, 2, -2, -2), Corner, Corner);
    painter.end();

    auto shadow = std::make_shared<DecorationShadow>();
    shadow->setPadding(QMarginsF(pad, pad, pad, pad));
    shadow->setInnerShadowRect(QRectF(size / 2, size / 2, 1, 1));
    shadow->setShadow(image);
    return shadow;
}

// ---------------------------------------------------------------------------------------------------------------- buttons

Button::Button(DecorationButtonType type, Frame *frame)
    : DecorationButton(type, frame, frame)
{
    // a button that can do nothing here is not there, instead of standing there gray
    DecoratedWindow *window = frame->window();
    switch (type) {
    case DecorationButtonType::Minimize:
        setVisible(window->isMinimizeable());
        connect(window, &DecoratedWindow::minimizeableChanged, this, &Button::setVisible);
        break;
    case DecorationButtonType::Maximize:
        setVisible(window->isMaximizeable());
        connect(window, &DecoratedWindow::maximizeableChanged, this, &Button::setVisible);
        break;
    case DecorationButtonType::Close:
        setVisible(window->isCloseable());
        connect(window, &DecoratedWindow::closeableChanged, this, &Button::setVisible);
        break;
    case DecorationButtonType::Shade:
        setVisible(window->isShadeable());
        connect(window, &DecoratedWindow::shadeableChanged, this, &Button::setVisible);
        break;
    case DecorationButtonType::Menu:
        connect(window, &DecoratedWindow::iconChanged, this, [this] { update(); });
        break;
    default:
        break;
    }

    m_strength = wantedGround();
    m_ground.setEasingCurve(QEasingCurve::OutCubic);
    connect(&m_ground, &QVariantAnimation::valueChanged, this, [this](const QVariant &value) {
        m_strength = value.toReal();
        update();
    });
    connect(this, &DecorationButton::hoveredChanged, this, &Button::answer);
    connect(this, &DecorationButton::pressedChanged, this, &Button::answer);
    connect(this, &DecorationButton::checkedChanged, this, &Button::answer);
}

qreal Button::wantedGround() const
{
    if (type() == DecorationButtonType::Close && isHovered()) {
        return 1; // red, see paint()
    }
    if (isPressed() && isHovered()) {
        return GroundPressed;
    }
    // for "maximize" the sign itself says whether it is on
    const bool on = isChecked() && type() != DecorationButtonType::Maximize;
    return on ? GroundChecked : isHovered() ? GroundHovered : 0;
}

void Button::answer()
{
    const qreal wanted = wantedGround();
    const int duration = animated(ShortDuration);
    m_ground.stop();
    m_push = isPressed() && isHovered() ? 1 : 0;
    // a press shows in the next picture; everything else comes and goes softly
    if (m_push || duration <= 0) {
        m_strength = wanted;
        update();
    } else if (wanted != m_strength) {
        m_ground.setDuration(duration);
        m_ground.setStartValue(m_strength);
        m_ground.setEndValue(wanted);
        m_ground.start();
    }
}

void Button::place(const QRectF &ground, const QMarginsF &reach)
{
    m_reach = reach;
    setGeometry(ground + reach);
}

void Button::paint(QPainter *painter, const QRectF &repaintArea)
{
    if (!isVisible() || !geometry().intersects(repaintArea)) {
        return;
    }
    const Frame *frame = static_cast<const Frame *>(decoration());
    const QRectF box = geometry() - m_reach;
    const qreal unit = box.width() / ButtonSize;
    const bool closes = type() == DecorationButtonType::Close;

    painter->save();
    painter->setRenderHint(QPainter::Antialiasing);
    painter->setPen(Qt::NoPen);
    QColor sign = frame->text();
    if (m_strength > 0) {
        QColor color = sign;
        qreal strength = m_strength;
        if (closes) {
            color = frame->warning();
            strength *= m_push ? 0.75 : 1;
            // the sign goes over to the color of the title bar together with the ground
            const qreal t = m_strength;
            const QColor to = frame->ground();
            sign = QColor::fromRgbF(sign.redF() + (to.redF() - sign.redF()) * t, sign.greenF() + (to.greenF() - sign.greenF()) * t,
                                    sign.blueF() + (to.blueF() - sign.blueF()) * t);
        }
        painter->setBrush(withAlpha(color, strength));
        painter->drawRoundedRect(box, ButtonCorner * unit, ButtonCorner * unit);
    }

    if (type() == DecorationButtonType::Menu) {
        const qreal size = frame->snap(18 * unit);
        const QRectF at(frame->snap(box.center().x() - size / 2), frame->snap(box.center().y() - size / 2), size, size);
        decoration()->window()->icon().paint(painter, at.toRect());
    } else {
        const qreal scale = decoration()->window()->scale();
        const qreal line = std::max(1.0, std::round(Line * unit * scale)) / scale;
        painter->setBrush(Qt::NoBrush);
        painter->setPen(QPen(sign, line, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        if (m_push) {
            painter->translate(box.center());
            painter->scale(PressedSign, PressedSign);
            painter->translate(-box.center());
        }
        drawSign(painter, box, line);
    }
    painter->restore();
}

// All signs stand on a field of 10 by 10 in the middle of the button.
void Button::drawSign(QPainter *painter, const QRectF &box, qreal line) const
{
    const Frame *frame = static_cast<const Frame *>(decoration());
    const qreal u = box.width() / ButtonSize;
    // straight lines are sharp only when their middle stands on the middle of a pixel, or between two pixels when they are an even number of them wide
    const qreal cx = frame->snap(box.center().x() - line / 2) + line / 2;
    const qreal cy = frame->snap(box.center().y() - line / 2) + line / 2;
    painter->translate(cx, cy);
    const auto at = [frame, u](qreal length) { return frame->snap(length * u); };
    const auto P = [u](qreal x, qreal y) { return QPointF(x * u, y * u); };

    switch (type()) {
    case DecorationButtonType::Minimize:
        painter->drawLine(QPointF(-at(5), 0), QPointF(at(5), 0));
        break;
    case DecorationButtonType::Maximize:
        if (isChecked()) {
            // two windows, one behind the other
            const qreal r = at(3), d = at(3);
            painter->drawRoundedRect(QRectF(QPointF(-r - at(1), -r + at(1)), QPointF(r - at(1), r + at(1))), 1.5 * u, 1.5 * u);
            QPainterPath behind;
            const qreal left = -r - at(1) + d, top = -r + at(1) - d + at(0.5), right = r - at(1) + d, bottom = r + at(1) - d;
            const qreal c = 1.5 * u;
            behind.moveTo(left, top);
            behind.lineTo(right - c, top);
            behind.quadTo(right, top, right, top + c);
            behind.lineTo(right, bottom);
            painter->drawPath(behind);
        } else {
            const qreal r = at(4.5);
            painter->drawRoundedRect(QRectF(QPointF(-r, -r), QPointF(r, r)), 2 * u, 2 * u);
        }
        break;
    case DecorationButtonType::Close: {
        // a slanting line of one pixel looks paler than a straight one
        QPen pen = painter->pen();
        pen.setWidthF(line * 1.25);
        painter->setPen(pen);
        const qreal r = 4.5 * u;
        painter->drawLine(QPointF(-r, -r), QPointF(r, r));
        painter->drawLine(QPointF(r, -r), QPointF(-r, r));
        break;
    }
    case DecorationButtonType::ApplicationMenu:
        for (int i = -1; i <= 1; ++i) {
            painter->drawLine(QPointF(-at(5), i * at(3.5)), QPointF(at(5), i * at(3.5)));
        }
        break;
    case DecorationButtonType::ContextHelp: {
        QPainterPath mark(P(-2.6, -2.4));
        mark.cubicTo(P(-2.4, -5.6), P(2.8, -5.6), P(2.8, -2.2));
        mark.cubicTo(P(2.8, 0), P(0, 0.2), P(0, 2));
        painter->drawPath(mark);
        painter->drawPoint(P(0, 4.8));
        break;
    }
    case DecorationButtonType::OnAllDesktops: // a pin
        painter->drawPolygon(QPolygonF({P(-2, -5), P(2, -5), P(2, -1), P(3.6, 1.6), P(-3.6, 1.6), P(-2, -1)}));
        painter->drawLine(P(0, 1.6), P(0, 5));
        break;
    case DecorationButtonType::KeepAbove:
    case DecorationButtonType::KeepBelow: {
        const qreal s = type() == DecorationButtonType::KeepAbove ? 1 : -1;
        painter->drawLine(P(-5, -4.8 * s), P(5, -4.8 * s));
        painter->drawLine(P(0, 5 * s), P(0, -1.4 * s));
        painter->drawPolyline(QPolygonF({P(-3.2, 1.8 * s), P(0, -1.4 * s), P(3.2, 1.8 * s)}));
        break;
    }
    case DecorationButtonType::Shade: {
        const qreal s = isChecked() ? -1 : 1;
        painter->drawLine(P(-5, -4), P(5, -4));
        painter->drawPolyline(QPolygonF({P(-3.5, 2 + 1.75 * s), P(0, 2 - 1.75 * s), P(3.5, 2 + 1.75 * s)}));
        break;
    }
    case DecorationButtonType::ExcludeFromCapture: { // an eye, crossed out when the window is hidden
        QPainterPath eye(P(-6, 0));
        eye.cubicTo(P(-3, -5), P(3, -5), P(6, 0));
        eye.cubicTo(P(3, 5), P(-3, 5), P(-6, 0));
        painter->drawPath(eye);
        painter->drawEllipse(QPointF(0, 0), 1.6 * u, 1.6 * u);
        if (isChecked()) {
            painter->drawLine(P(-5, 5), P(5, -5));
        }
        break;
    }
    default:
        break;
    }
}

// ---------------------------------------------------------------------------------------------------------------- frame

Frame::Frame(QObject *parent, const QVariantList &args)
    : Decoration(parent, args)
{
    ++frames;
}

Frame::~Frame()
{
    if (--frames == 0) {
        shadows.fill(nullptr);
    }
}

bool Frame::init()
{
    const DecoratedWindow *w = window();
    const DecorationSettings *s = settings().get();

    // several things change together when a window is maximized or the settings are read again: the buttons are placed once, afterwards
    m_place.setSingleShot(true);
    m_place.setInterval(0);
    connect(&m_place, &QTimer::timeout, this, &Frame::placeButtons);

    m_shadow.setEasingCurve(QEasingCurve::OutCubic);
    m_shadow.setStartValue(0.0);
    m_shadow.setEndValue(1.0);
    connect(&m_shadow, &QVariantAnimation::valueChanged, this, &Frame::updateShadow);

    connect(s, &DecorationSettings::borderSizeChanged, this, &Frame::recalculate);
    connect(s, &DecorationSettings::fontChanged, this, &Frame::recalculate);
    connect(s, &DecorationSettings::spacingChanged, this, &Frame::recalculate);
    connect(s, &DecorationSettings::reconfigured, this, &Frame::recalculate);
    connect(s, &DecorationSettings::decorationButtonsLeftChanged, this, &Frame::createButtons);
    connect(s, &DecorationSettings::decorationButtonsRightChanged, this, &Frame::createButtons);

    connect(w, &DecoratedWindow::adjacentScreenEdgesChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::maximizedChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::maximizedHorizontallyChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::maximizedVerticallyChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::shadedChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::nextScaleChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::paletteChanged, this, &Frame::recalculate);
    connect(w, &DecoratedWindow::captionChanged, this, [this] { update(titleBar()); });
    connect(w, &DecoratedWindow::widthChanged, this, &Frame::placeButtons);
    connect(this, &Decoration::bordersChanged, this, &Frame::placeButtons);
    connect(w, &DecoratedWindow::activeChanged, this, [this](bool active) {
        recalculate();
        m_shadow.stop();
        const int duration = animated(ShortDuration);
        if (duration <= 0) {
            updateShadow();
            return;
        }
        m_shadow.setDuration(duration);
        m_shadow.setDirection(active ? QAbstractAnimation::Forward : QAbstractAnimation::Backward);
        m_shadow.start();
    });

    recalculate();
    createButtons();
    updateShadow();
    return true;
}

QColor Frame::ground() const
{
    return window()->color(window()->isActive() ? ColorGroup::Active : ColorGroup::Inactive, ColorRole::TitleBar);
}

QColor Frame::text() const
{
    return window()->color(window()->isActive() ? ColorGroup::Active : ColorGroup::Inactive, ColorRole::Foreground);
}

QColor Frame::warning() const
{
    return window()->color(ColorGroup::Warning, ColorRole::Foreground);
}

qreal Frame::unit() const
{
    return std::max(1.0, QFontInfo(settings()->font()).pixelSize() / StandardLetters);
}

// A window that touches an edge of the screen or another one of a pair has square corners: between two round ones the desktop would shine through.
bool Frame::square() const
{
    return window()->isMaximized() || window()->adjacentScreenEdges() != Qt::Edges();
}

// No border is the normal case: the window's content goes to the edge. A person can choose one in KDE's settings, for more room to take it.
qreal Frame::borderSize(bool bottom) const
{
    if (style() == Style::Shadow) {
        return 0;
    }
    switch (settings()->borderSize()) {
    case BorderSize::None:
        return 0;
    case BorderSize::NoSides:
        return bottom ? snap(4) : 0;
    case BorderSize::Tiny:
        return snap(bottom ? 4 : 2);
    case BorderSize::Normal:
        return snap(4);
    case BorderSize::Large:
        return snap(6);
    case BorderSize::VeryLarge:
        return snap(8);
    case BorderSize::Huge:
        return snap(12);
    case BorderSize::VeryHuge:
        return snap(18);
    case BorderSize::Oversized:
        return snap(28);
    }
    return 0;
}

void Frame::recalculate()
{
    const Qt::Edges edges = window()->adjacentScreenEdges();
    const bool across = window()->isMaximizedHorizontally(), upright = window()->isMaximizedVertically();
    const qreal left = across || edges & Qt::LeftEdge ? 0 : borderSize(false);
    const qreal right = across || edges & Qt::RightEdge ? 0 : borderSize(false);
    const qreal bottom = upright || window()->isShaded() || edges & Qt::BottomEdge ? 0 : borderSize(true);
    qreal top = 0;
    if (style() == Style::Titled) {
        const qreal letters = QFontMetricsF(settings()->font()).height();
        top = snap(std::max(ButtonSize * unit(), letters) + 2 * ButtonPadding * unit());
    }
    const qreal corner = square() ? 0 : snap(Corner);
    const BorderRadius radius(corner);
    BorderOutline edge;
    if (!window()->isMaximized()) {
        // the text's color, faint, as around every surface of the look
        const QColor color = window()->color(ColorGroup::Active, ColorRole::Foreground);
        const qreal width = std::max(pixelSize(window()->nextScale()), snap(1));
        edge = BorderOutline(width, withAlpha(color, EdgeStrength), radius);
    }
    setState([&](DecorationState *state) {
        state->setBorders(QMarginsF(left, top, right, bottom));
        state->setBorderRadius(radius);
        state->setBorderOutline(edge);
    });

    // the edge can also be taken a little outside of the window, where it has no border of its own
    const qreal reach = snap(ResizeReach);
    setResizeOnlyBorders(QMarginsF(across || left > 0 ? 0 : reach, upright ? 0 : reach, across || right > 0 ? 0 : reach, upright || bottom > 0 ? 0 : reach));
    setOpaque(corner == 0 && ground().alpha() == 255);
    updateTitleBar();
    m_place.start();
    update();
}

void Frame::updateTitleBar()
{
    // above and beside it the window's edge can be taken, unless it lies at the edge of the screen
    const Qt::Edges edges = window()->adjacentScreenEdges();
    const qreal strip = std::max<qreal>(1, snap(2));
    const qreal top = window()->isMaximizedVertically() || edges & Qt::TopEdge ? 0 : strip;
    const qreal side = window()->isMaximizedHorizontally() ? 0 : strip;
    setTitleBar(QRectF(side, top, std::max(0.0, size().width() - 2 * side), std::max(0.0, borderTop() - top)));
}

void Frame::createButtons()
{
    qDeleteAll(m_atStart);
    qDeleteAll(m_atEnd);
    m_atStart.clear();
    m_atEnd.clear();
    if (style() != Style::Titled) {
        return;
    }
    const auto fill = [this](QList<Button *> &group, const QList<DecorationButtonType> &types) {
        for (DecorationButtonType type : types) {
            Button *button = new Button(type, this);
            connect(button, &DecorationButton::visibilityChanged, this, &Frame::placeButtons);
            group << button;
        }
    };
    fill(m_atStart, settings()->decorationButtonsLeft());
    fill(m_atEnd, settings()->decorationButtonsRight());
    placeButtons();
}

void Frame::placeButtons()
{
    m_place.stop();
    updateTitleBar();
    if (style() != Style::Titled) {
        return;
    }
    // with a language that is written from right to left the whole bar is turned around
    const bool turned = QGuiApplication::layoutDirection() == Qt::RightToLeft;
    const Qt::Edges edges = window()->adjacentScreenEdges();
    const qreal width = size().width(), height = borderTop();
    const qreal button = snap(ButtonSize * unit()), gap = snap(ButtonGap * unit()), side = snap(ButtonPadding * unit());
    const qreal y = snap((height - button) / 2);
    const bool atTop = window()->isMaximizedVertically() || edges & Qt::TopEdge;

    const auto place = [&](const QList<Button *> &group, bool left) {
        QList<Button *> visible;
        for (Button *b : group) {
            if (b->isVisible()) {
                visible << b;
            }
        }
        const bool atEdge = left ? window()->isMaximizedHorizontally() || edges & Qt::LeftEdge : window()->isMaximizedHorizontally() || edges & Qt::RightEdge;
        qreal inset = side + (left ? borderLeft() : borderRight());
        // from the window's edge to its middle; the settings name both groups from left to right, or turned around
        const bool backwards = left == turned;
        for (int i = 0; i < visible.size(); ++i) {
            Button *b = visible[backwards ? visible.size() - 1 - i : i];
            const qreal here = b->type() == DecorationButtonType::Spacer ? snap(button / 2) : button;
            const qreal x = left ? inset : snap(width - inset - here);
            QMarginsF reach(gap / 2, atTop ? y : 0, gap / 2, 0);
            if (i == 0 && atEdge) {
                left ? reach.setLeft(inset) : reach.setRight(inset);
            }
            b->place(QRectF(x, y, here, button), reach);
            inset += here + gap;
        }
    };
    place(turned ? m_atEnd : m_atStart, true);
    place(turned ? m_atStart : m_atEnd, false);
    update(titleBar());
}

void Frame::updateShadow()
{
    const bool active = window()->isActive();
    qreal strength = active ? 1 : 0;
    if (m_shadow.state() == QAbstractAnimation::Running) {
        strength = m_shadow.currentValue().toReal();
    }
    const int step = std::clamp(qRound(strength * ShadowSteps), 0, ShadowSteps);
    std::shared_ptr<DecorationShadow> &wanted = shadows[step];
    if (!wanted) {
        wanted = makeShadow(step);
    }
    setShadow(wanted);
}

void Frame::paint(QPainter *painter, const QRectF &repaintArea)
{
    painter->save();
    painter->setRenderHint(QPainter::Antialiasing);
    painter->setPen(Qt::NoPen);
    painter->setBrush(ground());
    painter->drawRoundedRect(rect(), borderRadius().topLeft(), borderRadius().topLeft());
    painter->restore();
    if (style() != Style::Titled || !repaintArea.intersects(QRectF(0, 0, size().width(), borderTop()))) {
        return;
    }

    const bool turned = QGuiApplication::layoutDirection() == Qt::RightToLeft;
    const qreal padding = snap(TitlePadding * unit());
    qreal left = padding, right = size().width() - padding;
    const auto narrow = [&](const QList<Button *> &group, bool atLeft) {
        for (const Button *button : group) {
            if (button->isVisible()) {
                atLeft ? left = std::max(left, button->geometry().right() + padding / 2) : right = std::min(right, button->geometry().left() - padding / 2);
            }
        }
    };
    narrow(turned ? m_atEnd : m_atStart, true);
    narrow(turned ? m_atStart : m_atEnd, false);
    if (right - left > padding) {
        painter->save();
        painter->setFont(settings()->font());
        painter->setPen(text());
        const QString caption = QFontMetricsF(settings()->font()).elidedText(window()->caption(), Qt::ElideRight, right - left);
        painter->drawText(QRectF(left, 0, right - left, borderTop()), Qt::AlignVCenter | Qt::AlignAbsolute | (turned ? Qt::AlignRight : Qt::AlignLeft) | Qt::TextSingleLine, caption);
        painter->restore();
    }
    for (const QList<Button *> &group : {m_atStart, m_atEnd}) {
        for (Button *button : group) {
            button->paint(painter, repaintArea);
        }
    }
}

} // namespace Tgos

K_PLUGIN_FACTORY_WITH_JSON(TgosFrameFactory, "frame.json", registerPlugin<Tgos::Frame>();)

#include "frame.moc"
