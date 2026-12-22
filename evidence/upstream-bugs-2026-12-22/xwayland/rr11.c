/* rr11: the refresh rate as RandR 1.1 clients are told it by the server (RRVerticalRefresh), and by 32-bit arithmetic as in Wine/SDL2-style integer code */
#include <X11/Xlib.h>
#include <X11/extensions/Xrandr.h>
#include <stdint.h>
#include <stdio.h>
int main(void){ Display *d = XOpenDisplay(0); if(!d) return 1; Window w = DefaultRootWindow(d);
 XRRScreenConfiguration *c = XRRGetScreenInfo(d, w); Rotation r; int cur = XRRConfigCurrentConfiguration(c,&r); int ns; XRRScreenSize *s = XRRConfigSizes(c,&ns);
 printf("RandR 1.1: current size %dx%d rate %d Hz\n", s[cur].width, s[cur].height, XRRConfigCurrentRate(c));
 for(int i=0;i<ns;i++){int n; short *q=XRRConfigRates(c,i,&n); int bad=0; for(int j=0;j<n;j++) if (i<4) printf("  %dx%d: %d Hz\n", s[i].width,s[i].height,q[j]);}
 XRRScreenResources *sr = XRRGetScreenResourcesCurrent(d,w); XRROutputInfo *oi=XRRGetOutputInfo(d,sr,sr->outputs[0]);
 for(int j=0;j<sr->nmode;j++) if(sr->modes[j].id==oi->modes[0]){ XRRModeInfo *m=&sr->modes[j]; uint32_t dots=m->hTotal*m->vTotal; uint32_t k=((uint32_t)m->dotClock+dots/2)/dots;
  printf("RandR 1.2: %ux%u clock %lu -> %.3f Hz, rounded in 32 bits %u Hz\n", m->width,m->height,m->dotClock,(double)m->dotClock/dots,k);} return 0;}
