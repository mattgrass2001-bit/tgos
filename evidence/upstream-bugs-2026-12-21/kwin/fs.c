// Prints the size an X11 window gets when it asks for fullscreen, next to RandR's monitor and the EWMH desktop size.
#include <X11/Xlib.h>
#include <X11/Xatom.h>
#include <X11/extensions/Xrandr.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static long prop(Display *d, Window w, const char *n, long *v, int max) {
    Atom t; int f; unsigned long c, a; unsigned char *p = NULL;
    if (XGetWindowProperty(d, w, XInternAtom(d, n, False), 0, max, False, XA_CARDINAL, &t, &f, &c, &a, &p) || !p) return 0;
    for (unsigned long i = 0; i < c && i < (unsigned long)max; i++) v[i] = ((long *)p)[i];
    XFree(p); return c;
}
static void state(Display *d, Window w, const char *a, int on) {
    XEvent e; memset(&e, 0, sizeof e);
    e.xclient.type = ClientMessage; e.xclient.window = w; e.xclient.format = 32;
    e.xclient.message_type = XInternAtom(d, "_NET_WM_STATE", False);
    e.xclient.data.l[0] = on; e.xclient.data.l[1] = XInternAtom(d, a, False); e.xclient.data.l[3] = 1;
    XSendEvent(d, DefaultRootWindow(d), False, SubstructureRedirectMask | SubstructureNotifyMask, &e); XSync(d, False);
}
static void drain(Display *d, int ms) { for (int i = 0; i < ms / 10; i++) { while (XPending(d)) { XEvent e; XNextEvent(d, &e); } usleep(10000); } }
static void show(Display *d, Window w, const char *l) {
    Window r, c; int x, y; unsigned W, H, b, dep; int ax, ay;
    XGetGeometry(d, w, &r, &x, &y, &W, &H, &b, &dep); XTranslateCoordinates(d, w, r, 0, 0, &ax, &ay, &c);
    printf("%-12s %ux%u+%d+%d\n", l, W, H, ax, ay);
}
/* what Wine does before it asks for fullscreen (dlls/winex11.drv/window.c, window_set_net_wm_fullscreen_monitors) */
static void monitors(Display *d, Window w, int mapped) {
    long v[4] = {0, 0, 0, 0};
    if (!mapped) { XChangeProperty(d, w, XInternAtom(d, "_NET_WM_FULLSCREEN_MONITORS", False), XA_CARDINAL, 32, PropModeReplace, (unsigned char *)v, 4); return; }
    XEvent e; memset(&e, 0, sizeof e);
    e.xclient.type = ClientMessage; e.xclient.window = w; e.xclient.format = 32;
    e.xclient.message_type = XInternAtom(d, "_NET_WM_FULLSCREEN_MONITORS", False); e.xclient.data.l[4] = 1;
    XSendEvent(d, DefaultRootWindow(d), False, SubstructureRedirectMask | SubstructureNotifyMask, &e); XSync(d, False);
}
int main(void) {
    Display *d = XOpenDisplay(NULL); if (!d) { puts("no display"); return 1; }
    int n; XRRMonitorInfo *m = XRRGetMonitors(d, DefaultRootWindow(d), True, &n);
    for (int i = 0; i < n; i++) printf("randr        %dx%d+%d+%d\n", m[i].width, m[i].height, m[i].x, m[i].y);
    long v[4] = {0}; if (prop(d, DefaultRootWindow(d), "_NET_DESKTOP_GEOMETRY", v, 2)) printf("desktop      %ldx%ld\n", v[0], v[1]);
    if (prop(d, DefaultRootWindow(d), "_NET_WORKAREA", v, 4)) printf("workarea     %ldx%ld+%ld+%ld\n", v[2], v[3], v[0], v[1]); else puts("workarea     (not set)");
    Window w = XCreateSimpleWindow(d, DefaultRootWindow(d), 0, 0, 800, 600, 0, 0, 0);
    XSelectInput(d, w, StructureNotifyMask); XStoreName(d, w, "fs"); XMapWindow(d, w); drain(d, 400); show(d, w, "normal");
    state(d, w, "_NET_WM_STATE_FULLSCREEN", 1); drain(d, 500); show(d, w, "fullscreen");
    monitors(d, w, 1); drain(d, 400); show(d, w, "fs+monitors");
    state(d, w, "_NET_WM_STATE_FULLSCREEN", 0); drain(d, 300); show(d, w, "restored");
    return 0;
}
