/* gnome-kiosk takes a picture of its screen only for programs that it trusts, unless its "unsafe mode" is on; it has no option for that. Loaded into it by inside.sh. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stddef.h>

int meta_context_setup(void *context, void *error) {
    int (*real)(void *, void *) = dlsym(RTLD_NEXT, "meta_context_setup");
    void (*set)(void *, const char *, ...) = dlsym(RTLD_DEFAULT, "g_object_set");
    int ok = real(context, error);
    set(context, "unsafe-mode", 1, NULL);
    return ok;
}
