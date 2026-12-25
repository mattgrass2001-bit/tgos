// One floating bar, for a new account and for somebody who has removed it (right-click on the desktop, Enter Edit Mode, Add Panel). Start on the left, the programs in the middle, the status and the time on the right.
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
// a program that is not in the system would stand there as an empty sheet of paper
programs.writeConfig("launchers", ["preferred://browser", "preferred://filemanager", "applications:steam.desktop", "applications:net.lutris.Lutris.desktop",
                                   "applications:io.github.kolunmi.Bazaar.desktop", "applications:org.tgos.Dashboard.desktop", "applications:systemsettings.desktop"]
    .filter(program => !program.startsWith("applications:") || applicationExists(program.slice(13))));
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
clock.writeConfig("fontSize", 10);
clock.writeConfig("fontWeight", 400);               // the clock's own default is 50, hardly readable
// the day and the month as each language writes them; look-for-this-account has the same list
const dates = [["en_US", "ddd MMM d"], ["ja", "M月d日(ddd)"], ["zh", "M月d日 ddd"], ["ko", "M월 d일 (ddd)"], ["hu", "MMM d., ddd"], ["", "ddd d MMM"]];
clock.writeConfig("customDateFormat", dates.find(x => locale.startsWith(x[0]))[1]);
