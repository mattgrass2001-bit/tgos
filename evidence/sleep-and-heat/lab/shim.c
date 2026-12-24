#define _GNU_SOURCE
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/wait.h>
#include <dlfcn.h>
extern char **environ;
static int hook(const char *s){
  if(!s||(strcmp(s,"mem\n")&&strcmp(s,"standby\n")&&strcmp(s,"freeze\n")))return -1;
  char w[16]; strcpy(w,s); w[strcspn(w,"\n")]=0;
  pid_t p=fork(); if(!p){unsetenv("LD_PRELOAD"); execl("/usr/bin/bash","bash","/lab/kernel.sh",w,NULL); _exit(9);}
  int st=0; waitpid(p,&st,0); return WEXITSTATUS(st);
}
int fputs(const char*s,FILE*f){int r=hook(s); if(r==0)return 1; if(r>0){errno=r;return EOF;} int(*o)(const char*,FILE*)=dlsym(RTLD_NEXT,"fputs"); return o(s,f);}
int fputs_unlocked(const char*s,FILE*f){int r=hook(s); if(r==0)return 1; if(r>0){errno=r;return EOF;} int(*o)(const char*,FILE*)=dlsym(RTLD_NEXT,"fputs_unlocked"); return o(s,f);}
