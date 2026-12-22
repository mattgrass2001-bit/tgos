/* Draw on radeonsi through Mesa's amdgpu drm-shim (no GPU) while fail.so makes some CS ioctls fail with ENOMEM. */
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
int main(int argc, char **argv)
{
   int frames = argc > 1 ? atoi(argv[1]) : 20, robust = argc > 2 && atoi(argv[2]);
   EGLDisplay d = eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
   if (!eglInitialize(d, NULL, NULL)) { printf("eglInitialize failed %x\n", eglGetError()); return 2; }
   eglBindAPI(EGL_OPENGL_ES_API);
   EGLint ca[] = {EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_NONE}, n; EGLConfig c;
   eglChooseConfig(d, ca, &c, 1, &n);
   EGLint xa[] = {EGL_CONTEXT_CLIENT_VERSION, 2, robust ? EGL_CONTEXT_OPENGL_RESET_NOTIFICATION_STRATEGY_EXT : EGL_NONE, EGL_LOSE_CONTEXT_ON_RESET_EXT, EGL_NONE};
   EGLContext x = eglCreateContext(d, c, EGL_NO_CONTEXT, xa);
   if (!x || !eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, x)) { printf("context failed %x\n", eglGetError()); return 2; }
   printf("%s; %s\n", glGetString(GL_VERSION), glGetString(GL_RENDERER)); fflush(stdout);
   PFNGLGETGRAPHICSRESETSTATUSEXTPROC st = (void *)eglGetProcAddress("glGetGraphicsResetStatusEXT");
   GLuint t, f; glGenTextures(1, &t); glBindTexture(GL_TEXTURE_2D, t);
   glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 64, 64, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
   glGenFramebuffers(1, &f); glBindFramebuffer(GL_FRAMEBUFFER, f);
   glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, t, 0);
   double t0 = now(), worst = 0;
   for (int i = 0; i < frames; i++) { double a = now(); glClearColor(i / 255.f, 0, 0, 1); glClear(GL_COLOR_BUFFER_BIT); glFinish(); a = now() - a; if (a > worst) worst = a; }
   printf("frames: %d, %.0f ms, longest frame %.0f ms, reset status: 0x%x, GL error 0x%x\n", frames, now() - t0, worst, robust && st ? st() : 0, glGetError());
   return 0;
}
