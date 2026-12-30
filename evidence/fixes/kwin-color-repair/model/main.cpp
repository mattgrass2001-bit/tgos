// Runs KWin v6.8.4's own ColorPipeline and DrmAbstractColorOp::matchPipeline (unchanged files) against
// a model of amdgpu's DCN 4.01 plane pipeline (list of ops: v7.3.9-ogc2 amdgpu_dm_colorop.c). No card.
#include "drm_colorop.h"
#include "drm_commit.h"
#include <cstdio>
#include <cmath>
#include <cstring>
#include <algorithm>
#include <functional>
#include <random>
using namespace KWin;
using N=Named1DLutType;
typedef std::array<double,3> V;
static double pqE(double x){const double m1=.1593017578125,m2=78.84375,c1=.8359375,c2=18.8515625,c3=18.6875;double p=std::pow(std::max(x,0.0),1/m2);return std::pow(std::max(p-c1,0.0)/(c2-c3*p),1/m1);} // ->1=10000
static double pqO(double y){const double m1=.1593017578125,m2=78.84375,c1=.8359375,c2=18.8515625,c3=18.6875;y=std::clamp(y,0.0,1.0);double p=std::pow(y,m1);return std::pow((c1+c2*p)/(1+c3*p),m2);}
// CRTC GAMMA_LUT: KWin fills 4096 even entries, amdgpu resamples to 16 segments per octave, 2^-12..1
static double crtcLut(const std::vector<double>&t,double x,bool resample){auto ev=[&](double x){double q=std::clamp(x,0.0,1.0)*(t.size()-1);int a=std::min<int>(q,t.size()-2);return t[a]+(t[a+1]-t[a])*(q-a);};
 if(!resample)return ev(x); x=std::clamp(x,0.0,1.0);double lo,hi;const double b=1.0/4096;if(x<b){lo=0;hi=b;}else{int o=std::min<int>(std::floor(std::log2(x)),-1);double s=std::ldexp(1.0,o)/16;lo=std::floor(x/s)*s;hi=lo+s;}double a=ev(lo),c=ev(hi);return a+(c-a)*(x-lo)/(hi-lo);}
struct Chain{ DrmGpu g; DrmObject o{&g}; std::vector<std::unique_ptr<DrmAbstractColorOp>> ops; std::vector<std::pair<char,std::vector<DrmProperty*>>> d; std::vector<std::unique_ptr<DrmProperty>> props;
 template<class T> T*P(const char*n){auto p=std::make_unique<T>(&o,n);T*r=p.get();props.push_back(std::move(p));return r;}
 DrmAbstractColorOp*head=nullptr;
 void add(char t,int size=0,std::vector<N> curves={}){ // called last to first
  auto by=P<DrmProperty>("BYPASS");
  if(t=='C'){auto v=P<DrmEnumProperty<N>>("CURVE");v->have=curves;ops.push_back(std::make_unique<DrmNamed1DLut>(head,v,by));d.insert(d.begin(),{t,{v,by}});}
  if(t=='M'){auto v=P<DrmProperty>("MULT");ops.push_back(std::make_unique<DrmMultiplier>(head,v,by));d.insert(d.begin(),{t,{v,by}});}
  if(t=='X'){auto v=P<DrmProperty>("CTM");ops.push_back(std::make_unique<Matrix3x4ColorOp>(head,v,by));d.insert(d.begin(),{t,{v,by}});}
  if(t=='L'){auto v=P<DrmProperty>("LUT");auto i=P<DrmEnumProperty<Lut1DInterpolation>>("I");ops.push_back(std::make_unique<DrmLutColorOp32>(head,v,i,size,by));d.insert(d.begin(),{t,{v,by}});}
  if(t=='3'){auto v=P<DrmProperty>("LUT3");auto i=P<DrmEnumProperty<Lut3DInterpolation>>("I");ops.push_back(std::make_unique<DrmLut3DColorOp>(head,v,by,size,i));d.insert(d.begin(),{t,{v,by}});}
  if(t=='F'){auto v=P<DrmEnumProperty<FixedMatrixType>>("FM");ops.push_back(std::make_unique<FixedMatrix>(head,v,by));d.insert(d.begin(),{t,{v,by}});}
  head=ops.back().get(); }
 static double q213(double v,bool f312){double d=f312?4096:8192,m=f312?7.9998:3.9999;return std::round(std::clamp(v,-(f312?8.0:4.0),m)*d)/d;} // mpc401_set_gamut_remap: S2.13, S3.12 if a coefficient is above 3.9999
 static double cf12(double v){if(v==0)return 0;int e;double m=std::frexp(v,&e);return std::ldexp(std::round(m*8192)/8192,e);} // dcn10_set_hdr_multiplier: 12 bit mantissa
 static double fx(uint64_t v){double m=double(v&~(1ull<<63))/4294967296.0;return v>>63?-m:m;}
 std::string desc(DrmAtomicCommit&c){std::string s;static const char*cn[]={"sRGB","sRGBinv","PQ","PQinv","g22","g22inv"};int k=0;
  for(auto&[t,p]:d){k++; if(c.props[p[1]]==1)continue; char b[300];
   if(t=='C')snprintf(b,300,"%d:curve %s; ",k,cn[c.props[p[0]]]);
   if(t=='M')snprintf(b,300,"%d:mult %.5g; ",k,fx(c.props[p[0]]));
   if(t=='X'){auto m=(const uint64_t*)c.blobs[p[0]]->data.data();snprintf(b,300,"%d:3x4[%.4g %.4g %.4g +%.3g / %.4g %.4g %.4g +%.3g / %.4g %.4g %.4g +%.3g]; ",k,fx(m[0]),fx(m[1]),fx(m[2]),fx(m[3]),fx(m[4]),fx(m[5]),fx(m[6]),fx(m[7]),fx(m[8]),fx(m[9]),fx(m[10]),fx(m[11]));}
   if(t=='L')snprintf(b,300,"%d:1D LUT; ",k); if(t=='3')snprintf(b,300,"%d:3D LUT; ",k); if(t=='F')snprintf(b,300,"%d:fixed; ",k); s+=b;} return s;}
 V run(DrmAtomicCommit&c,V x){ for(auto&[t,p]:d){ if(c.props[p[1]]==1)continue;
   if(t=='C'){N n=N(c.props[p[0]]);for(auto&v:x){switch(n){case N::gamma22:v=std::pow(std::max(v,0.0),2.2);break;case N::gamma22_Inverse:v=std::pow(std::clamp(v,0.0,1.0),1/2.2);break;case N::PQ_125:v=125*pqE(v);break;case N::PQ_125_Inverse:v=pqO(v/125);break;default:abort();}}}
   if(t=='M'){for(auto&v:x)v*=cf12(fx(c.props[p[0]]));}
   if(t=='X'){auto m=(const uint64_t*)c.blobs[p[0]]->data.data();V r;double g=0;for(int i=0;i<12;i++)g=std::max(g,std::abs(fx(m[i])));bool f=g>3.9999;for(int i=0;i<3;i++)r[i]=q213(fx(m[i*4]),f)*x[0]+q213(fx(m[i*4+1]),f)*x[1]+q213(fx(m[i*4+2]),f)*x[2]+q213(fx(m[i*4+3]),f);x=r;}
   if(t=='L'){auto l=(const LutComponent32*)c.blobs[p[0]]->data.data();int n=c.blobs[p[0]]->data.size()/16;for(int i=0;i<3;i++){std::vector<double> t(n);for(int j=0;j<n;j++)t[j]=(i==0?l[j].red:i==1?l[j].green:l[j].blue)/4294967295.0;x[i]=crtcLut(t,x[i],true);}}
   if(t=='3'){auto l=(const LutComponent32*)c.blobs[p[0]]->data.data();int n=std::lround(std::cbrt(c.blobs[p[0]]->data.size()/16));int a[3];double f[3];for(int i=0;i<3;i++){double q=std::clamp(x[i],0.0,1.0)*(n-1);a[i]=std::min(int(q),n-2);f[i]=q-a[i];}
     auto g=[&](int r,int gg,int b){auto&e=l[(a[2]+b)*n*n+(a[1]+gg)*n+a[0]+r];return V{e.red/4294967295.0,e.green/4294967295.0,e.blue/4294967295.0};};
     int ord[3]={0,1,2};std::sort(ord,ord+3,[&](int p,int q){return f[p]>f[q];});int cur[3]={0,0,0};V prev=g(0,0,0),r=prev;for(int s=0;s<3;s++){cur[ord[s]]=1;V nx=g(cur[0],cur[1],cur[2]);for(int i=0;i<3;i++)r[i]+=(nx[i]-prev[i])*f[ord[s]];prev=nx;}x=r;}
  } return x;}
};
static void dcn(Chain&c){ std::vector<N> e{N::sRGB,N::PQ_125,N::gamma22},i{N::sRGB_Inverse,N::PQ_125_Inverse,N::gamma22_Inverse};
 c.add('L',4096);c.add('C',0,e);c.add('3',17);c.add('L',4096);c.add('C',0,i);c.add('X');c.add('M');c.add('C',0,e);c.add('F'); }
static QVector3D ev(const ColorPipeline&p,V x){return p.evaluate(QVector3D(x[0],x[1],x[2]));}
struct Out{double peak,ref,minl;bool wcg;double sdrWide;};
static std::shared_ptr<ColorDescription> encoding(const Out&o){ // DrmOutput::createColorDescription, HDR + EDID source
 Colorimetry native=Colorimetry(xy{0.68,0.32},xy{0.265,0.69},xy{0.15,0.06},xy{0.3127,0.3290});
 return std::make_shared<ColorDescription>(o.wcg?Colorimetry::BT2020:native,TransferFunction(TransferFunction::PerceptualQuantizer),o.ref,o.minl,o.ref,o.peak,native,Colorimetry::BT709.interpolateGamutTo(native,o.sdrWide)); }
static void test(const char*name,std::shared_ptr<ColorDescription> src,const Out&o,RenderingIntent it,ColorPipeline::InputType ty,double night=1){
 auto enc0=encoding(o); auto enc=enc0; auto encoding2=enc0;
 if(night!=1){ // DrmOutput::applyNightLight with sRGB factors (1, x, x*x)
  QVector3D f(1,night,night*night); auto cd=enc0;
  auto xyzf=cd->containerColorimetry().fromXYZ()*Colorimetry::BT709.toXYZ()*f; // approximation of adaptChannelFactors
  float m=std::max({xyzf.x(),xyzf.y(),xyzf.z()}); xyzf/=m;
  auto nw=XYZ::fromVector(cd->containerColorimetry().toXYZ()*xyzf).toxyY();
  enc=cd->withWhitepoint(nw)->dimmed(nw.Y); encoding2=enc0->withReference(enc->referenceLuminance()); }
 auto blend=enc->withTransferFunction(TransferFunction(TransferFunction::gamma22,0,o.peak));
 auto base=ColorPipeline::create(blend,encoding2,RenderingIntent::AbsoluteColorimetricNoAdaptation,ColorPipeline::InputType::FixedPoint);
 auto layer=ColorPipeline::create(src,blend,it,ty);
 QString s;QDebug(&s)<<layer;
 printf("\n### %s (peak %g, ref %g, wcg %d, SDR intensity %g)\n  KWin layer pipeline, %zu operations: %s\n",name,o.peak,o.ref,o.wcg,o.sdrWide,layer.ops.size(),qPrintable(s.simplified()));
 {DrmGpu g;DrmObject ob(&g);DrmProperty pr(&ob,"GAMMA_LUT");DrmLutColorOp16 l(nullptr,&pr,nullptr,4096,nullptr);DrmAtomicCommit cm(&g);QString q;QDebug(&q)<<base;printf("  CRTC part: %s, GAMMA_LUT alone %s it\n",qPrintable(q.simplified()),l.matchPipeline(&cm,base)?"CAN do":"can NOT do");}
 auto lin=blend->withTransferFunction(TransferFunction(TransferFunction::linear,0,o.peak));
 auto post=ColorPipeline::create(lin,blend,RenderingIntent::AbsoluteColorimetricNoAdaptation,ColorPipeline::InputType::FixedPoint).merged(base);
 auto linl=ColorPipeline::create(src,lin,it,ty);
 for(int mode=0;mode<2;mode++){ auto&pl=mode?linl:layer;auto&cr=mode?post:base;
  Chain c;dcn(c);DrmAtomicCommit cm(&c.g);bool ok=c.head->matchPipeline(&cm,pl);
  printf("  %s: plane %s\n",mode?"v6.8.4, one layer (encode moved to CRTC)":"with MR 10567 (whole pipeline in the plane)",ok?("MATCH "+c.desc(cm)).c_str():"NO MATCH -> composed (or, with 10567, the v6.8.4 path is tried)");
  if(!ok)continue; std::vector<double> tt[3];for(int k=0;k<3;k++){tt[k].resize(4096);for(int i=0;i<4096;i++){double q=i/4095.0;auto w=ev(cr,{q,q,q});tt[k][i]=std::round(std::clamp<double>(k==0?w.x():k==1?w.y():w.z(),0,1)*65535)/65535;}}auto&t=tt[1];
  double wg=0,wc=0,wr=0;int wgi=0;double sum=0;std::mt19937 r(1);std::uniform_real_distribution<double> u(0,1);
  auto err=[&](V x,bool grey,int i){V h=c.run(cm,x);double e=0;auto full=layer.merged(base);auto q=layer.evaluate(QVector3D(x[0],x[1],x[2]));auto truth=base.evaluate(q);V tr{truth.x(),truth.y(),truth.z()}; 
    double er=0;for(int k=0;k<3;k++){e=std::max(e,std::abs(crtcLut(tt[k],h[k],true)-tr[k])*1023);} (void)full;(void)er; return e;};
  for(int i=0;i<256;i++){double g=i/255.0;double e=err({g,g,g},true,i);if(e>wg){wg=e;wgi=i;}}
  int big=0;const bool hdrsrc=src->transferFunction().type==TransferFunction::PerceptualQuantizer; const double sm=src->maxHdrLuminance().value_or(1000);
  auto toC=src->containerColorimetry().fromXYZ()*enc->masteringColorimetry().toXYZ();
  for(int i=0;i<4000;i++){V c0{u(r),u(r),u(r)};if(hdrsrc){double L=0.01*std::pow(std::min(sm,4000.0)/0.01,u(r));auto q=toC*QVector3D(c0[0]*L,c0[1]*L,c0[2]*L);c0={pqO(q.x()/1e4),pqO(q.y()/1e4),pqO(q.z()/1e4)};}double e=err(c0,false,i);sum+=e;if(e>wc)wc=e;if(e>4)big++;}
  printf("     error on the wire against KWin's own arithmetic, in 10-bit PQ codes: grey ramp worst %.1f (at 8-bit shade %d); 4000 random colors (HDR10: inside P3, up to the source's peak) worst %.1f, mean %.2f, above 4 codes %.1f %%\n",wg,wgi,wc,sum/4000,big/40.0);
  {double wn=0;for(int i=0;i<40;i++){double g=i/255.;V h=c.run(cm,{g,g,g});auto t2=base.evaluate(layer.evaluate(QVector3D(g,g,g)));wn=std::max(wn,std::abs(pqE(crtcLut(t,h[1],true))-pqE(t2.y()))*1e4);}printf("     shades 0 to 39: worst error %.4f nits\n",wn);}
  printf("     dark grey shades 1 2 4 8 12 16 24 32: ");for(int i:{1,2,4,8,12,16,24,32})printf("%.1f ",err({i/255.,i/255.,i/255.},true,i));printf("\n");
 }}
int main(){ using I=RenderingIntent;using T=ColorPipeline::InputType;
 TransferFunction pq(TransferFunction::PerceptualQuantizer);
 auto srgb=ColorDescription::sRGB;
 auto pqd=[&](double ref,double avg,double mx){return std::make_shared<ColorDescription>(Colorimetry::BT2020,pq,ref,pq.minLuminance,avg,mx);};
 auto hw=[&](double p,double r,bool w,double s){return Out{p,r,0.005,w,s};};
 for(auto o:{hw(1000,203,true,0),hw(1000,203,false,0),hw(1000,203,true,1),hw(450,203,true,0),hw(1000,140,true,0)}) test("(a) sRGB surface of Xwayland",srgb,o,I::Perceptual,T::FixedPoint);
 Out o=hw(1000,203,true,0);
 test("(a) sRGB with Night Light",srgb,o,I::Perceptual,T::FixedPoint,0.8);
 test("(b) HDR10 Wine with Night Light",pqd(203,203,1000),o,I::Perceptual,T::FixedPoint,0.8);
 auto mesaRef=TransferFunction::defaultReferenceLuminanceFor(TransferFunction::PerceptualQuantizer);
 printf("default PQ reference %g\n",mesaRef);
 test("(b) HDR10, Mesa WSI, no metadata (max 10000)",pqd(mesaRef,10000,10000),o,I::Perceptual,T::FixedPoint);
 test("(b) HDR10, Mesa WSI, max_cll 1000 max_fall 400",pqd(mesaRef,400,1000),o,I::Perceptual,T::FixedPoint);
 test("(b) HDR10, Mesa WSI, max_cll 4000",pqd(mesaRef,400,4000),o,I::Perceptual,T::FixedPoint);
 test("(b) HDR10 of Wine (type Windows: ref 203, max 1000)",pqd(203,203,1000),o,I::Perceptual,T::FixedPoint);
 test("(b) the same, panel peak 450",pqd(203,203,1000),hw(450,203,true,0),I::Perceptual,T::FixedPoint);
 test("(b) the same, wide gamut off",pqd(203,203,1000),hw(1000,203,false,0),I::Perceptual,T::FixedPoint);
 auto sc=std::make_shared<ColorDescription>(Colorimetry::BT709,TransferFunction(TransferFunction::linear,0,80),203,0,203,1000,Colorimetry::BT2020,Colorimetry::BT709);
 test("scRGB FP16 of Wine",sc,o,I::Perceptual,T::FloatingPoint);
 test("(b) HDR10 max 1000 on a panel with peak 1300",pqd(203,203,1000),hw(1300,203,true,0),I::Perceptual,T::FixedPoint);
 // question 6: the preferred description itself
 auto enc=encoding(o);auto bl=enc->withTransferFunction(TransferFunction(TransferFunction::gamma22,0,o.peak));
 test("KWin's own preferred description",bl,o,I::Perceptual,T::FixedPoint);
 // SDR output (HDR off), night light: CRTC part
 auto sdr=std::make_shared<ColorDescription>(Colorimetry::BT709,TransferFunction(TransferFunction::gamma22,0.01,200),200,0.01,200,200);
 printf("\nHDR off, sRGB surface to blend space: %zu operations\n",ColorPipeline::create(srgb,sdr,I::Perceptual,T::FixedPoint).ops.size());
}
