/* xwayland-cvt.c itself (-DSRC names it) with stubs, over many sizes and rates, then sizes whose refresh rate is not known. From the independent review; cvt.sh builds it. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <libxcvt/libxcvt.h>
typedef int Bool; typedef uint32_t CARD32; typedef uint16_t CARD16;
#define TRUE 1
#define FALSE 0
#define min(a,b) (((a) < (b)) ? (a) : (b))
#define DebugF(...) do{}while(0)
typedef struct { CARD32 id; CARD16 width,height; CARD32 dotClock; CARD16 hSyncStart,hSyncEnd,hTotal,hSkew,vSyncStart,vSyncEnd,vTotal,nameLength; CARD32 modeFlags; } xRRModeInfo;
typedef struct { xRRModeInfo mode; } RRModeRec, *RRModePtr;
static RRModeRec g; static RRModePtr RRModeGet(xRRModeInfo*m,const char*n){ g.mode=*m; return &g; }
#include SRC
static unsigned rr(xRRModeInfo*m){ CARD32 dots=m->hTotal*m->vTotal; if(!dots) return 0; CARD32 r=(m->dotClock+dots/2)/dots; return r>0xffff?0xffff:r; }
int main(void){ static const int s[][2]={{640,480},{1366,768},{1920,1080},{1919,1079},{2560,1440},{3440,1440},{3840,1600},{3840,2160},{5120,1440},{5120,2160},{5120,2880},{6016,3384},{6144,3456},{7680,2160},{7680,4320},{10240,4320},{15360,8640},{16384,16384},{2160,3840},{4320,7680},{32767,32767}};
 long bad=0,zero=0,all=0,cap=0;
 for(unsigned i=0;i<sizeof s/sizeof*s;i++) for(int mhz=1000;mhz<=2500000;mhz+=(mhz<600000?250:7000)){ RRModePtr m=xwayland_cvt(s[i][0],s[i][1],mhz/1000.0,0,0); if(!m) continue; all++;
  double r=(double)m->mode.dotClock/((double)m->mode.hTotal*m->mode.vTotal), want=mhz/1000.0; int capped=(double)s[i][0]*s[i][1]*want>4294967295.0; cap+=capped;
  int b=!capped && !(fabs(r-want)<0.02*want+1); int z=rr(&m->mode)==0 && want>=1; bad+=b; zero+=z;
  static int pb,pz; if((b&&pb++<12)||(z&&pz++<12)) printf("%s%s %dx%d@%.3f: clock %u total %ux%u -> %.3f Hz, RandR 1.1 %u Hz\n",b?"WRONG ":"",z?"ZERO":"",s[i][0],s[i][1],want,m->mode.dotClock,m->mode.hTotal,m->mode.vTotal,r,rr(&m->mode)); }
 printf("%ld modes, %ld cannot fit, %ld others wrong, %ld are 0 Hz for RandR 1.1\n",all,cap,bad,zero);
 static const int u[][2]={{3840,2160},{10240,4320},{10240,5760},{15360,8640}}; for(int i=0;i<4;i++){ RRModePtr m=xwayland_cvt(u[i][0],u[i][1],0,0,0); printf("refresh rate not known, %dx%d: clock %u total %ux%u -> %.3f Hz\n",u[i][0],u[i][1],m->mode.dotClock,m->mode.hTotal,m->mode.vTotal,(double)m->mode.dotClock/m->mode.hTotal/m->mode.vTotal); } return 0;}
