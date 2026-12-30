// near-the-maximum.cpp: the second model, night-light.cpp, with six more questions. Its output is near-the-maximum.out.
// build.sh compiles it with KWin's patched source.
//
// The desktops, the windows, Night Light, the plane's color steps and the arithmetic of the comparison are those of
// night-light.cpp. New are the screens whose peak is near the game's maximum, a grid of colors that reaches the screen's
// peak, the count of the values that are off, KWin's own Night Light factors (sampleColorTemperature in
// src/3rdparty/colortemperature.h) beside the ones that night-light.cpp has entered, and the same comparison on the
// signal behind the desktop's own conversion.
#include "drm_colorop.h"
#include "drm_commit.h"
#include "3rdparty/colortemperature.h"
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>
using namespace KWin;

using Description = std::shared_ptr<ColorDescription>;

// A number as the kernel takes it: a sign and 32 bits behind the point.
static double fx(uint64_t v)
{
    bool negative = v >> 63;
    double d = (v & ~(1ull << 63)) / 4294967296.0;
    return negative ? -d : d;
}

// A conversion in the words of night-light.out.
static std::string ops(const ColorPipeline &p)
{
    std::string all;
    char s[200];
    for (auto &o : p.ops) {
        if (auto t = std::get_if<ColorTransferFunction>(&o.operation)) {
            snprintf(s, sizeof s, "   TF%d[%g,%g]", t->tf.type, t->tf.minLuminance, t->tf.maxLuminance);
        } else if (auto t = std::get_if<InverseColorTransferFunction>(&o.operation)) {
            snprintf(s, sizeof s, "   inv%d[%g,%g]", t->tf.type, t->tf.minLuminance, t->tf.maxLuminance);
        } else if (auto m = std::get_if<ColorMultiplier>(&o.operation)) {
            snprintf(s, sizeof s, "   mult(%g %g %g)", m->factors.x(), m->factors.y(), m->factors.z());
        } else if (std::get_if<ColorMatrix>(&o.operation)) {
            snprintf(s, sizeof s, "   MATRIX");
        } else if (auto c = std::get_if<ColorClamp>(&o.operation)) {
            snprintf(s, sizeof s, "   clamp(%g %g)", c->m_minValue, c->m_maxValue);
        } else if (std::get_if<ColorTonemapper>(&o.operation)) {
            snprintf(s, sizeof s, "   TONEMAP");
        } else {
            snprintf(s, sizeof s, "   yuv/other");
        }
        all += s;
    }
    return all;
}

// The color steps of a plane, as in night-light.cpp: a fixed matrix, a curve, a multiplier, a 3x4 matrix, a curve,
// a table, a 3D table, a curve and a second table.
struct Plane
{
    DrmEnumProperty<FixedMatrixType> fm{"1fm", 63};
    DrmProperty fmb{"1fm.bypass"};
    DrmEnumProperty<Named1DLutType> dg{"2degam", 1 | 4 | 16};
    DrmProperty dgb{"2degam.bypass"};
    DrmProperty mu{"3mult"}, mub{"3mult.bypass"}, ma{"4ctm"}, mab{"4ctm.bypass"};
    DrmEnumProperty<Named1DLutType> sh{"5shaper", 2 | 8 | 32};
    DrmProperty shb{"5shaper.bypass"}, sl{"6shlut"}, slb{"6shlut.bypass"}, l3{"7lut3d"}, l3b{"7lut3d.bypass"};
    DrmEnumProperty<Lut1DInterpolation> i1{"i1", 1};
    DrmEnumProperty<Lut3DInterpolation> i3{"i3", 1};
    DrmEnumProperty<Named1DLutType> bl{"8blend", 1 | 4 | 16};
    DrmProperty blb{"8blend.bypass"}, bu{"9bllut"}, bub{"9bllut.bypass"};
    DrmLutColorOp32 o9{nullptr, &bu, &i1, 4096, &bub};
    DrmNamed1DLut o8{&o9, &bl, &blb};
    DrmLut3DColorOp o7{&o8, &l3, &l3b, 17, &i3};
    DrmLutColorOp32 o6{&o7, &sl, &i1, 4096, &slb};
    DrmNamed1DLut o5{&o6, &sh, &shb};
    Matrix3x4ColorOp o4{&o5, &ma, &mab};
    DrmMultiplier o3{&o4, &mu, &mub};
    DrmNamed1DLut o2{&o3, &dg, &dgb};
    FixedMatrix o1{&o2, &fm, &fmb};
};

// What Night Light makes of a screen's description: applyNightLight in KWin's drm_output.cpp, as in night-light.cpp.
static Description night(Description o, QVector3D f)
{
    QVector3D a = ColorDescription::sRGB->containerColorimetry().relativeColorimetricTo(o->containerColorimetry()) * f;
    a.setX(std::max(a.x(), 0.0001f));
    a.setY(std::max(a.y(), 0.0001f));
    a.setZ(std::max(a.z(), 0.0001f));
    auto w = XYZ::fromVector(o->containerColorimetry().toXYZ() * a).toxyY();
    return o->withWhitepoint(w)->dimmed(w.Y);
}

static Description sdr(Colorimetry c)
{
    return std::make_shared<ColorDescription>(c, TransferFunction(TransferFunction::gamma22, 0.01, 200), 200, 0.01, 200, 200, c, Colorimetry::BT709);
}

static Description hdr(double white, double peak)
{
    return std::make_shared<ColorDescription>(Colorimetry::BT2020, TransferFunction(TransferFunction::PerceptualQuantizer), white, 0.005, peak, peak, Colorimetry::BT2020, Colorimetry::BT709);
}

static Description window(TransferFunction t, Colorimetry c, double white, double max)
{
    return std::make_shared<ColorDescription>(c, t, white, t.minLuminance, max, max);
}

// The grid of night-light.cpp ends at this PQ value, a little below 1000 nits.
static const double modelTop = 0.7518;

// How far two results are apart, over all channel values of the grid.
struct Measure
{
    int values = 0, over1 = 0, over4 = 0;
    int over4AtLowest = 0;                        // of over4: KWin's arithmetic is at its clamp's lowest value, the hardware below
    double sum = 0, worst = 0;                    // steps
    QVector3D worstIn, worstInNits;
    int worstChannel = 0;
    double worstKWin = 0, worstHardware = 0;      // nits
    double largestOver1 = 0, brightestOver1 = 0;  // nits

    void add(double steps, double kwin, double hardware, int channel, const QVector3D &in, const QVector3D &inNits, bool atLowest)
    {
        if (steps > 1) {
            over1++;
            largestOver1 = std::max(largestOver1, std::fabs(kwin - hardware));
            brightestOver1 = std::max(brightestOver1, std::max(kwin, hardware));
        }
        if (steps > 4) {
            over4++;
            over4AtLowest += atLowest;
        }
        if (steps > worst) {
            worst = steps;
            worstIn = in;
            worstInNits = inNits;
            worstChannel = channel;
            worstKWin = kwin;
            worstHardware = hardware;
        }
        sum += steps;
        values++;
    }
    double mean() const
    {
        return sum / values;
    }
};

struct Answer
{
    bool identity = false, hardware = false, computed = false;
    std::string steps;     // the plane's steps that are in use
    std::string pipeline;  // the conversion that KWin asks for
    std::string desktop;   // the desktop's own conversion, from the colors in which KWin mixes windows to the signal
    Measure mixing;        // as night-light.cpp compares: in the colors in which KWin mixes windows
    Measure signal;        // behind the desktop's own conversion; only for a desktop with HDR
    bool hasSignal = false;
    int above = 0;                            // values whose own input is above the window's maximum
    double aboveLeast = 0, aboveMost = 0;     // how many steps the hardware is brighter there
    double aboveKWin = 0, aboveHardware = 0;  // nits, at aboveMost
};

// One window that fills the screen of one desktop. `colors` says whether to compare the colors (night-light.cpp does it
// for the windows with RGB). `top` is the PQ value at which the grid of a PQ window ends.
static Answer ask(const Description &desktop, QVector3D nightLight, const Description &win, bool colors, double top, double windowMax)
{
    Answer r;
    // as tryKmsColorOffloading in KWin's drm_output.cpp: windows are mixed in gamma 2.2, up to the peak that Night Light has dimmed
    auto cd = night(desktop, nightLight);
    double mx = cd->maxHdrLuminance().value_or(cd->referenceLuminance());
    auto bl = cd->transferFunction().type == TransferFunction::gamma22 ? cd : cd->withTransferFunction(TransferFunction(TransferFunction::gamma22, 0, mx));
    auto enc = desktop->withReference(cd->referenceLuminance());
    auto post = ColorPipeline::create(bl, enc, RenderingIntent::AbsoluteColorimetricNoAdaptation, ColorPipeline::InputType::FixedPoint);
    r.desktop = ops(post);
    auto pp = ColorPipeline::create(win, bl, RenderingIntent::Perceptual, ColorPipeline::InputType::FixedPoint);
    r.pipeline = ops(pp);
    r.identity = pp.isIdentity();
    if (r.identity) {
        return r;
    }
    Plane pl;
    DrmAtomicCommit c(nullptr);
    r.hardware = pl.o1.matchPipeline(&c, pp);
    if (!r.hardware) {
        return r;
    }
    for (auto &[k, v] : c.v) {
        if (k.find("bypass") != std::string::npos && !v) {
            r.steps += " " + k.substr(0, k.find('.'));
        }
    }
    // The comparison knows one setting only: curve, multiplier (or none), matrix, inverse gamma 2.2 curve.
    int dgv = c.v["2degam"], shv = c.v["5shaper"];
    auto x = c.b["4ctm"];
    bool known = (r.steps == " 2degam 3mult 4ctm 5shaper" || r.steps == " 2degam 4ctm 5shaper")
        && (dgv == int(Named1DLutType::PQ_125) || dgv == int(Named1DLutType::gamma22))
        && shv == int(Named1DLutType::gamma22_Inverse) && x;
    if (!colors || !known) {
        return r;
    }
    r.computed = true;
    r.hasSignal = desktop->transferFunction().type == TransferFunction::PerceptualQuantizer;
    // the lowest value of the clamp in KWin's conversion; the hardware's setting has no clamp
    double lowest = -1;
    for (auto &o : pp.ops) {
        if (auto clamp = std::get_if<ColorClamp>(&o.operation)) {
            lowest = clamp->m_minValue;
        }
    }
    bool isPq = dgv == int(Named1DLutType::PQ_125);
    const TransferFunction pq(TransferFunction::PerceptualQuantizer);
    auto d = (uint64_t *)x->d.data();
    for (int rr = 0; rr <= 16; rr++) {
        for (int g = 0; g <= 16; g++) {
            for (int b = 0; b <= 16; b++) {
                double t16 = isPq ? top : 1;
                QVector3D in(rr * t16 / 16, g * t16 / 16, b * t16 / 16);
                // KWin's own arithmetic (ColorPipeline::evaluate)
                auto e = pp.evaluate(in);
                // the hardware: the curve (PQ gives 125 for 10,000 nits), the multiplier, the matrix with 13 bits
                // behind the point, the inverse gamma 2.2 curve, which cuts at 0 and 1
                TransferFunction t(isPq ? TransferFunction::PerceptualQuantizer : TransferFunction::gamma22, 0, isPq ? 125 : 1);
                auto l = t.encodedToNits(in) * float(c.v["3mult.bypass"] ? 1 : fx(c.v["3mult"]));
                QVector3D o;
                for (int i = 0; i < 3; i++) {
                    double a = 0;
                    for (int j = 0; j < 3; j++) {
                        a += std::round(fx(d[i * 4 + j]) * 8192) / 8192 * l[j];
                    }
                    o[i] = a + fx(d[i * 4 + 3]);
                }
                TransferFunction u(TransferFunction::gamma22, 0, 1);
                auto h = u.nitsToEncoded(o);
                // night-light.cpp's comparison: both as light in the colors in which KWin mixes windows, written as a PQ signal
                TransferFunction mix(TransferFunction::gamma22, 0, mx);
                auto en = mix.encodedToNits(e), hn = mix.encodedToNits(h);
                auto A = pq.nitsToEncoded(en), B = pq.nitsToEncoded(hn);
                // and both behind the desktop's own conversion, which is the screen's signal
                auto sA = post.evaluate(e), sB = post.evaluate(h);
                auto sen = desktop->transferFunction().encodedToNits(sA), shn = desktop->transferFunction().encodedToNits(sB);
                auto inNits = isPq ? TransferFunction(TransferFunction::PerceptualQuantizer, 0, 10000).encodedToNits(in) : QVector3D();
                for (int i = 0; i < 3; i++) {
                    bool atLowest = lowest >= 0 && en[i] <= lowest * 1.0002 && hn[i] < en[i];
                    r.mixing.add(std::fabs(A[i] - B[i]) * 1023, en[i], hn[i], i, in, inNits, atLowest);
                    if (r.hasSignal) {
                        r.signal.add(std::fabs(sA[i] - sB[i]) * 1023, sen[i], shn[i], i, in, inNits, atLowest);
                    }
                    if (isPq && inNits[i] > windowMax) {
                        double brighter = (B[i] - A[i]) * 1023;
                        if (!r.above || brighter < r.aboveLeast) {
                            r.aboveLeast = brighter;
                        }
                        if (!r.above || brighter > r.aboveMost) {
                            r.aboveMost = brighter;
                            r.aboveKWin = en[i];
                            r.aboveHardware = hn[i];
                        }
                        r.above++;
                    }
                }
            }
        }
    }
    return r;
}

static const char *channel[] = {"red", "green", "blue"};

static std::string path(const Answer &r)
{
    return r.identity ? "identity" : r.hardware ? "HARDWARE" + r.steps : "drawn";
}

static void meanAndWorst(const Answer &r)
{
    const Measure &m = r.mixing;
    if (r.computed) {
        printf(" mean %.2f worst %.1f at in(%.2f %.2f %.2f) %s KWin %.5f hardware %.5f", m.mean(), m.worst, m.worstIn.x(), m.worstIn.y(), m.worstIn.z(), channel[m.worstChannel],
               m.worstKWin, m.worstHardware);
    } else if (r.hardware) {
        printf(" colors not computed");
    }
}

static void counts(const Measure &m, bool lowest)
{
    printf(" mean %.2f   of %d values %d more than 1 step off, %d more than 4", m.mean(), m.values, m.over1, m.over4);
    if (lowest) {
        printf(" (%d of them at the lowest value)", m.over4AtLowest);
    }
    printf("   largest difference %.4f nits, brightest %.3f nits", m.largestOver1, m.brightestOver1);
    printf("   worst %.1f steps at in(%.2f %.2f %.2f) = (%.1f %.2f %.3f) nits, %s: KWin %.5f hardware %.5f nits", m.worst, m.worstIn.x(), m.worstIn.y(), m.worstIn.z(),
           m.worstInNits.x(), m.worstInNits.y(), m.worstInNits.z(), channel[m.worstChannel], m.worstKWin, m.worstHardware);
}

struct Light
{
    const char *name;
    QVector3D factors;
};

int main()
{
    const TransferFunction pq(TransferFunction::PerceptualQuantizer);
    const Light off{"none ", {1, 1, 1}};
    // the factors that night-light.cpp has entered, and KWin's own for the same temperatures
    const std::vector<Light> entered{{"4500K", {1, 0.71f, 0.46f}}, {"2700K", {1, 0.4f, 0.1f}}, {"1500K", {1, 0.17f, 0.0f}}};
    const std::vector<Light> kwins{{"4500K", sampleColorTemperature(4500)}, {"2700K", sampleColorTemperature(2700)}, {"1500K", sampleColorTemperature(1500)}};
    const auto pq1000 = window(pq, Colorimetry::BT2020, 203, 1000);

    puts("near-the-maximum.out: the second model of KWin's color repair, with six more questions.");
    puts("Printed by near-the-maximum.cpp, which build.sh compiles with KWin 6.8.4's source and the eight patches of packaging/kwin/patches.");
    puts("Level: UNIT. This is arithmetic on a computer without a graphics card. No picture was seen on a screen.");
    puts("");
    puts("How to read a line");
    puts("  HDR 203/1037     a desktop with HDR on (BT.2020, PQ), white at 203 nits, and a screen whose peak is 1037 nits. \"SDR sRGB\" and");
    puts("                   \"SDR EDID P3\" are desktops with HDR off, the second with the screen's P3 colors.");
    puts("  night            Night Light: \"none\" is off, else its color temperature.");
    puts("  RGB PQ1000       the window that fills the screen: HDR10 (BT.2020, PQ) that names 1000 nits as its maximum. The other windows are");
    puts("                   those of night-light.out.");
    puts("  HARDWARE         KWin's matching (DrmAbstractColorOp::matchPipeline) finds a setting of the plane's color steps for the conversion,");
    puts("                   so the picture can go to the screen as it is. The names behind it are the steps in use: 2degam a curve, 3mult a");
    puts("                   multiplier, 4ctm a 3x4 matrix, 5shaper a curve. The table of (e) leaves them out.");
    puts("  drawn            the matching finds none, and KWin draws the picture. \"identity\": there is nothing to convert.");
    puts("  mean, worst      how far the hardware's result is from KWin's own arithmetic (ColorPipeline::evaluate), in steps of the 1023 that a");
    puts("                   10-bit PQ signal has: the mean and the largest over the 14739 channel values (red, green and blue of 4913 colors,");
    puts("                   a grid with 17 steps a channel). Unless a section says otherwise, the grid of a PQ window ends at the PQ value 0.7518,");
    puts("                   a little below 1000 nits, as in night-light.cpp. The hardware is computed as the curve, the multiplier, the matrix");
    puts("                   rounded to 13 bits behind the point, and the inverse gamma 2.2 curve, which cuts at 0 and at 1. No other rounding");
    puts("                   of the hardware is in it.");
    puts("                   Both results are taken as light in the colors in which KWin mixes windows and written as a PQ signal, as in");
    puts("                   night-light.cpp, also for a desktop with HDR off. On an HDR desktop with Night Light off that is the screen's");
    puts("                   signal. With Night Light on, the desktop's own conversion comes behind it, with a multiplier for each channel.");
    puts("                   Sections (a) to (e) leave it out; (f) has it.");
    puts("  at in(r g b)     the color of the grid at which the worst value is, as the window's signal from 0 to 1, and the channel that is");
    puts("                   off. \"KWin\" and \"hardware\" are that channel's light in nits, in the colors in which KWin mixes windows.");
    puts("  colors not computed   the hardware takes the window, but the comparison is made only for the setting above. A video also goes");
    puts("                   through the hardware's fixed matrix, and its colors are not compared, as in night-light.out.");
    puts("  behind the |     the conversion that KWin asks for, in the words of night-light.out: TF2 is the PQ curve and TF3 gamma 2.2, each");
    puts("                   with its range in nits; inv is the inverse curve; mult(r g b) multiplies; clamp(a b) cuts at a and b nits;");
    puts("                   TONEMAP is KWin's tone mapping.");
    puts("                   The rule of patch 0006: a clamp(a b) right in front of inv[c,d] is dropped when a <= c + 0.02 and b >= 0.95 * d.");
    puts("");

    puts("== (a) An HDR10 game with a maximum of 1000 nits, Night Light off, on screens with a peak near 1000 nits");
    for (double peak : {950., 993., 999., 1000., 1001., 1015., 1037., 1040., 1052., 1053., 1060., 1100.}) {
        auto r = ask(hdr(203, peak), off.factors, pq1000, true, modelTop, 1000);
        printf("   HDR 203/%-5g night none   RGB PQ1000   %s", peak, path(r).c_str());
        meanAndWorst(r);
        printf(" |%s\n", r.pipeline.c_str());
    }
    puts("");

    puts("== (b) The same game on a screen with a peak of 1037 nits, Night Light on, with the factors of night-light.cpp");
    for (auto &n : entered) {
        auto r = ask(hdr(203, 1037), n.factors, pq1000, true, modelTop, 1000);
        printf("   HDR 203/1037  night %s  RGB PQ1000   %s", n.name, path(r).c_str());
        meanAndWorst(r);
        printf(" |%s\n", r.pipeline.c_str());
    }
    puts("");

    puts("== (c) The same game, Night Light off, with a grid that ends at the screen's peak and not below the game's maximum");
    puts("   \"above 1000 nits\": the channel values whose own input is brighter than the maximum that the game names (the last step of the");
    puts("   grid), of all values; by how many steps the hardware's result is brighter than KWin's there (the least and the most, where");
    puts("   they differ); and the light of both in nits where it is the most.");
    for (double peak : {1037., 1052.}) {
        double top = TransferFunction(TransferFunction::PerceptualQuantizer, 0, 10000).nitsToEncoded(QVector3D(peak, peak, peak)).x();
        auto r = ask(hdr(203, peak), off.factors, pq1000, true, top, 1000);
        printf("   HDR 203/%-5g night none   RGB PQ1000   grid ends at PQ %.4f   %s", peak, top, path(r).c_str());
        meanAndWorst(r);
        if (r.computed) {
            printf("   above 1000 nits: %d of %d values, hardware brighter by %.2f", r.above, r.mixing.values, r.aboveLeast);
            if (r.aboveMost - r.aboveLeast >= 0.005) {
                printf(" to %.2f", r.aboveMost);
            }
            printf(" steps, KWin %.2f hardware %.2f", r.aboveKWin, r.aboveHardware);
        }
        printf(" |%s\n", r.pipeline.c_str());
    }
    puts("");

    puts("== (d) The same game on a screen with a peak of 1000 nits, Night Light on: how many values are off, and by how much light");
    puts("   \"more than 1 step off\" and \"more than 4\": how many of the channel values. \"largest difference\" and \"brightest\": among the");
    puts("   values that are more than 1 step off, the largest difference between KWin and the hardware, and the brightest value, in nits.");
    puts("   \"worst\": the value that is the most steps off, with the game's color there as its signal and in nits, the channel, and that");
    puts("   channel's light in nits.");
    for (auto *set : {&entered, &kwins}) {
        printf("   with %s:\n", set == &entered ? "the factors of night-light.cpp" : "KWin's own factors");
        for (auto &n : *set) {
            auto r = ask(hdr(203, 1000), n.factors, pq1000, true, modelTop, 1000);
            printf("   HDR 203/1000  night %s  RGB PQ1000   %s", n.name, path(r).c_str());
            if (r.computed) {
                counts(r.mixing, false);
            }
            puts("");
        }
    }
    puts("");

    puts("== (e) The table of night-light.out with Night Light on, once with the factors of night-light.cpp and once with KWin's own");
    puts("   The factors are for red, green and blue in sRGB. KWin's own are sampleColorTemperature() of src/3rdparty/colortemperature.h,");
    puts("   which Night Light hands to the screen (NightLightManager::commitGammaRamps).");
    for (auto *set : {&entered, &kwins}) {
        printf("   %-31s", set == &entered ? "entered in night-light.cpp:" : "KWin's own:");
        for (auto &n : *set) {
            printf("   %s (%g %g %g)", n.name, n.factors.x(), n.factors.y(), n.factors.z());
        }
        puts("");
    }
    puts("   Each line: the path, and the mean and the worst in steps, with the entered factors; then the same with KWin's own. A line");
    puts("   in which the two paths differ ends with \"<- another path\". Night Light off needs no factors and is not repeated here.");
    struct Desktop
    {
        const char *name;
        Description d;
    };
    const std::vector<Desktop> desktops{{"SDR sRGB", sdr(Colorimetry::BT709)}, {"SDR EDID P3", sdr(Colorimetry::DisplayP3)}, {"HDR 203/1000", hdr(203, 1000)}, {"HDR 203/900", hdr(203, 900)}, {"HDR 203/960", hdr(203, 960)}, {"HDR 203/1060", hdr(203, 1060)}, {"HDR 203/800", hdr(203, 800)}};
    struct Window
    {
        const char *name;
        Description d;
        bool colors;
        double max;
    };
    const std::vector<Window> windows{
        {"sRGB window", ColorDescription::sRGB, true, 0},
        {"RGB PQ1000", pq1000, true, 1000},
        {"RGB PQ800", window(pq, Colorimetry::BT2020, 203, 800), true, 800},
        {"RGB PQ no meta", std::make_shared<ColorDescription>(Colorimetry::BT2020, TransferFunction(TransferFunction::PerceptualQuantizer)), true, 10000},
        {"NV12 default BT709 lim", ColorDescription::sRGB->withYuvCoefficients(YUVMatrixCoefficients::BT709, EncodingRange::Limited), false, 0},
        {"NV12 BT1886", window(TransferFunction(TransferFunction::BT1886), Colorimetry::BT709, 100, 100)->withYuvCoefficients(YUVMatrixCoefficients::BT709, EncodingRange::Limited), false, 0},
        {"P010 PQ1000", window(pq, Colorimetry::BT2020, 203, 1000)->withYuvCoefficients(YUVMatrixCoefficients::BT2020, EncodingRange::Limited), false, 0}};
    auto cell = [](const Answer &r) {
        char s[100];
        const char *p = r.identity ? "identity" : r.hardware ? "HARDWARE" : "drawn";
        if (r.computed) {
            snprintf(s, sizeof s, "%s mean %.2f worst %.1f", p, r.mixing.mean(), r.mixing.worst);
        } else {
            snprintf(s, sizeof s, "%s%s", p, r.hardware ? " colors not computed" : "");
        }
        return std::string(s);
    };
    int lines = 0;
    std::vector<std::string> differ;
    for (auto &o : desktops) {
        printf("== DESKTOP %s\n", o.name);
        for (auto &q : windows) {
            for (size_t i = 0; i < entered.size(); i++) {
                auto a = ask(o.d, entered[i].factors, q.d, q.colors, modelTop, q.max);
                auto b = ask(o.d, kwins[i].factors, q.d, q.colors, modelTop, q.max);
                bool other = a.identity != b.identity || a.hardware != b.hardware;
                printf("   %-22s night %s   %-32s   %s%s\n", q.name, entered[i].name, cell(a).c_str(), cell(b).c_str(), other ? "   <- another path" : "");
                lines++;
                if (other) {
                    differ.push_back(std::string(o.name) + ", " + q.name + ", night " + entered[i].name + ": " + path(a) + " with the entered factors, " + path(b) + " with KWin's own");
                }
            }
        }
    }
    printf("== Lines of (e) in which the path differs: %d of %d\n", (int)differ.size(), lines);
    for (auto &s : differ) {
        printf("   %s\n", s.c_str());
    }
    puts("");

    puts("== (f) The lines of (d) once more, with the steps counted on the signal that the screen gets");
    puts("   Here both results first go through the desktop's own conversion (ColorPipeline::evaluate), which is printed behind the |.");
    puts("   The steps are those of the screen's 10-bit PQ signal, and \"KWin\" and \"hardware\" are the screen's light in nits.");
    puts("   \"at the lowest value\": of the values more than 4 steps off, those at which KWin's arithmetic holds the channel at the lowest");
    puts("   value of its clamp, 0.005 nits, and the hardware, whose setting has no clamp, gives less. Night Light's multiplier for red is");
    puts("   above 1 and lifts that value over the signal's own lowest, 0.005 nits. The first line, Night Light off, is for comparison.");
    puts("   The table behind the planes, which does this conversion in the hardware, is taken as exact here; night-light.out compares");
    puts("   it with KWin's arithmetic in its lines \"LUT same with/without CTM\".");
    for (auto *set : {&entered, &kwins}) {
        printf("   with %s:\n", set == &entered ? "the factors of night-light.cpp" : "KWin's own factors");
        std::vector<Light> lights = *set;
        if (set == &entered) {
            lights.insert(lights.begin(), off);
        }
        for (auto &n : lights) {
            auto r = ask(hdr(203, 1000), n.factors, pq1000, true, modelTop, 1000);
            printf("   HDR 203/1000  night %s  RGB PQ1000   %s", n.name, path(r).c_str());
            if (r.computed && r.hasSignal) {
                counts(r.signal, true);
            }
            printf(" |%s\n", r.desktop.c_str());
        }
    }
}
