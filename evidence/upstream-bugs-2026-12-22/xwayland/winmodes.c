/* What a Windows game is told about the monitor: the current mode, and the best refresh rate offered for that size. */
#include <windows.h>
#include <stdio.h>
int main(void){ DEVMODEA m = { .dmSize = sizeof m }; EnumDisplaySettingsA(0, ENUM_CURRENT_SETTINGS, &m);
 DWORD w = m.dmPelsWidth, h = m.dmPelsHeight, best = 0; printf("current mode %lux%lu at %lu Hz", w, h, m.dmDisplayFrequency);
 for (DWORD i = 0; EnumDisplaySettingsA(0, i, &m); i++) if (m.dmPelsWidth == w && m.dmPelsHeight == h && m.dmDisplayFrequency > best) best = m.dmDisplayFrequency;
 printf(", highest refresh rate offered at that size %lu Hz\n", best); return 0; }
