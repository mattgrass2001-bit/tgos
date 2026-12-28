// The desktop of a new account: the floating bar and the look's picture
loadTemplate("org.tgos.bar");

for (const desktop of desktopsForActivity(currentActivity())) {
    desktop.wallpaperPlugin = "org.kde.image";
}
