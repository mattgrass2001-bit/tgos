// The desktop of a new account: one floating bar. Start on the left, the programs in the middle, the status and the time on the right.
const bar = new Panel;
bar.location = "bottom";
bar.height = 52;
bar.lengthMode = "fill";
bar.floating = true;
bar.hiding = "none";

bar.addWidget("org.kde.plasma.kickoff");
bar.addWidget("org.kde.plasma.pager");             // takes no room until there is a second desktop
bar.addWidget("org.kde.plasma.panelspacer");
const programs = bar.addWidget("org.kde.plasma.icontasks");
programs.currentConfigGroup = ["General"];
programs.writeConfig("launchers", ["preferred://filemanager", "preferred://browser", "applications:steam.desktop", "applications:net.lutris.Lutris.desktop",
                                   "applications:io.github.kolunmi.Bazaar.desktop", "applications:org.tgos.Dashboard.desktop", "applications:systemsettings.desktop"]);
programs.writeConfig("fill", false);
bar.addWidget("org.kde.plasma.panelspacer");

// languages whose letters need an input method get its button, as in KDE's own panel
if (["as", "bn", "bo", "brx", "doi", "gu", "hi", "ja", "kn", "ko", "kok", "ks", "lep", "mai", "ml", "mni", "mr", "ne", "or", "pa", "sa", "sat", "sd", "si", "ta", "te", "th", "ur", "vi",
     "zh_CN", "zh_TW"].includes(languageId)) {
    bar.addWidget("org.kde.plasma.kimpanel");
}
bar.addWidget("org.kde.plasma.systemtray");
bar.addWidget("org.kde.plasma.volume");            // network, sound, brightness, Bluetooth and power: the look's own, see the plasmoid
const clock = bar.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("dateDisplayFormat", 1);          // beside the time, in one line
clock.writeConfig("dateFormat", "custom");
clock.writeConfig("autoFontAndSize", false);        // the automatic size fills the bar
clock.writeConfig("fontFamily", "Adwaita Sans");
clock.writeConfig("fontWeight", 500);
clock.writeConfig("fontSize", 10);
clock.writeConfig("customDateFormat", /^(en_US|ja|zh|ko|hu)/.test(locale) ? "ddd MMM d" : "ddd d MMM");

for (const desktop of desktopsForActivity(currentActivity())) {
    desktop.wallpaperPlugin = "org.kde.image";
}
