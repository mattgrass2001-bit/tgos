/* Print every mode as RandR clients see it: size, dotClock, and the refresh rate computed as SDL, Wine and Chromium do. */
#include <X11/Xlib.h>
#include <X11/extensions/Xrandr.h>
#include <stdio.h>
int main(void){ Display *d = XOpenDisplay(0); if (!d) return 1;
 XRRScreenResources *r = XRRGetScreenResourcesCurrent(d, DefaultRootWindow(d));
 for (int o = 0; o < r->noutput; o++) { XRROutputInfo *oi = XRRGetOutputInfo(d, r, r->outputs[o]);
  for (int i = 0; i < oi->nmode; i++) for (int j = 0; j < r->nmode; j++) { XRRModeInfo *m = &r->modes[j]; if (m->id != oi->modes[i]) continue;
   printf("%s %ux%u clock %lu total %ux%u sync %u-%u %u-%u flags %lx refresh %.3f\n", i ? " " : "*", m->width, m->height, m->dotClock, m->hTotal, m->vTotal, m->hSyncStart, m->hSyncEnd, m->vSyncStart, m->vSyncEnd, m->modeFlags, (double)m->dotClock / ((double)m->hTotal * m->vTotal)); } }
 return 0; }
