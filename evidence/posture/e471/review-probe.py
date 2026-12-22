from tgos.policy import posture as ps
base=("tgos-posture:v2;lockdown=integrity;lsm=lockdown,bpf;sig_enforce=Y;kexec_load_disabled=1;iommus=1;"
      "groups={g};no_group=none;kernel={k};mem_encrypt={m};identity={i}")
def show(name,g,k,m,i,iso=True):
    p=ps.parse(base.format(g=g,k=k,m=m,i=i))
    if p is None: print(name,"UNPARSED");return
    f=ps.judge(p,True,force_isolation=iso)
    print(name,"bad=",f.bad,"unread=",f.unread)
show("passthrough everything 7.4","identity:30","7.4.0",0,"?")
show("passthrough everything 7.3","identity:30","7.3.6",0,"?")
show("kernel unread, vfio","DMA:3,identity:1","?",0,"1002.0300.1022.ivhd.f.vfio-pci.0")
show("kernel unread, sme","DMA:3,identity:1","?",1,"1002.0300.1022.ivhd.f.amdgpu.1")
