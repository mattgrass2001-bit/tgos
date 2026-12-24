#!/usr/bin/python3 -I
"""Fetches the pages that the entries added or changed on 2026-12-24 rest on, and looks for each quotation word for word in the page's text.

    python3 -I quote-check.py > quote-check.txt"""
import html
import http.cookiejar
import re
import sys
import urllib.request

STEAM = "https://steamcommunity.com/app/"
QUOTES = [
    # GTA V: the story mode without BattlEye (Rockstar's own page does not answer programs)
    ("https://www.gamingonlinux.com/2024/09/grand-theft-auto-v-gets-battleye-anti-cheat-breaks-online-play-on-steam-deck-linux", "You will be able to play GTAV Story Mode but unable to play GTA Online. Note: GTAV and GTA Online are not officially supported on Steam Deck"),
    ("https://www.gamingonlinux.com/anticheat/", "Single Player Only"),
    # Fortnite: tournaments
    ("https://onlineservices.epicgames.com/news/eac-linux-v2-brings-fortnite-to-linux-in-beta", "Tournaments have special integrity requirements that are not yet supported"),
    # Dead by Daylight: the copy from Epic's store
    ("https://raw.githubusercontent.com/AreWeAntiCheatYet/AreWeAntiCheatYet/master/games.json", "Epic Games Store is broken on Linux. Steam Recommended."),
    # Proton versions that Valve chose
    ("https://api.steamcmd.net/v1/info/2073850", '"recommended_runtime": "proton-experimental"'),
    ("https://api.steamcmd.net/v1/info/2698940", '"recommended_runtime": "proton-experimental"'),
    ("https://api.steamcmd.net/v1/info/2183900", '"recommended_runtime": "proton-experimental"'),
    ("https://api.steamcmd.net/v1/info/1808500", '"recommended_runtime": "proton-stable"'),
    ("https://steamstore-a.akamaihd.net/news/externalpost/steam_community_announcements/1806064758605463", "our required dependence on Proton Experimental"),
    ("https://www.gamingonlinux.com/anticheat/", "Currently it needs Proton Experimental"),
    ("https://www.gamingonlinux.com/2025/11/the-crew-motorfest-is-steam-deck-verified-with-the-season-8-update-out-now/", "Valve have it set to Proton Experimental by default"),
    ("https://www.gamingonlinux.com/2026/09/warhammer-40-000-space-marine-2-update-is-causing-issues-for-steamos-linux-players/", "Valve have the game set for Proton Experimental by default"),
    (STEAM + "2183900/discussions/0/589562254618265197/", "thanks to the updates in Proton Experimental that released on 09/21/2026"),
    ("https://raw.githubusercontent.com/wiki/ValveSoftware/Proton/Changelog.md", "Fixed Arc Raiders not being playable for some users after a recent game update."),
    (STEAM + "2183900/discussions/0/589562254618265197/", "There is also crashing on linux clients, no matter the settings used."),
    # Rocket League: the copy from Epic's store
    ("https://www.gamingonlinux.com/2026/04/rocket-league-adds-easy-anti-cheat-with-steam-deck-linux-still-supported/", "Testing it using the Heroic Games Launcher, getting into matches after this update has been no problem at all on the latest Fedora KDE 44"),
    # ARC Raiders and THE FINALS: which anti-cheats
    ("https://steamstore-a.akamaihd.net/news/externalpost/steam_community_announcements/1845383656378189", "In addition to kernel-level protection from Denuvo and detections from Anybrain"),
    ("https://steamstore-a.akamaihd.net/news/externalpost/steam_community_announcements/1816307528908827", "Anybrain rollout is also complete"),
    ("https://steamstore-a.akamaihd.net/news/externalpost/steam_community_announcements/1845383656378189", "which is currently being tested on a small scale in THE FINALS"),
    # Roblox and Sober
    ("https://sober.vinegarhq.org/", "It's not supported by Roblox and may be discontinued at any time."),
    ("https://devforum.roblox.com/t/improve-your-game-security-with-the-device-trust-api/4961129/60", "Sober pretends to be an Android device"),
    ("https://devforum.roblox.com/t/an-update-on-automated-action-against-modified-clients/3640609", "While we don't officially support Linux, we want to be clear that we never intentionally seek to break it"),
    # Counter-Strike 2 through Proton (Epic's help page about Fortnite's Performance Mode refuses this program; the README says how it was read)
    ("https://docs.bazzite.gg/Gaming/Common_gaming_issues/", "You may get VAC-banned for running CS2 through Proton"),
    # EA Javelin
    ("https://help.ea.com/en-ca/help/pc/ea-anticheat", "any game that uses EA Javelin anticheat protection won't be playable until you reinstall it"),
    (STEAM + "2807960/discussions/0/743820756921689532/", "I think it is unlikely we will see any support there any time soon, if ever."),
    (STEAM + "2807960/discussions/0/743820496266757086/", "Sadly, there are no plans for Linux support at the moment."),
    ("https://jobs.ea.com/en_US/careers/JobDetail/Sr-Manager-Anti-Cheat-Engineering/216759", "we are exploring SteamOS and other platforms"),
    (STEAM + "1238840/discussions/0/591817300395657033/", "Wine, Proton, and Steam Deck are not supported by this application"),
    (STEAM + "1238810/discussions/0/809101443875453586/", "Wine, Proton, and Steam Deck are not supported by this application"),
    ("https://www.gamingonlinux.com/2024/10/ea-anti-cheat-arrives-for-battlefield-1-breaking-it-on-steam-deck-linux/", "EA Anti-Cheat has now been rolled out into Battlefield 1"),
    ("https://www.gamingonlinux.com/2024/04/battlefield-v-now-broken-on-steam-deck-linux-with-ea-anticheat-live/", "EA anticheat has now been added into Battlefield V"),
    ("https://www.gamingonlinux.com/2024/05/ea-sports-wrc-is-adding-ea-anticheat-breaking-another-game-on-steam-deck-linux/", "will not run on the native Steam OS for Steam Deck following the release of EA anticheat"),
    ("https://www.gamingonlinux.com/2024/02/plants-vs-zombies-garden-warfare-2-adding-ea-anticheat-breaking-it-on-steam-deck-linux/", "Plants vs. Zombies Garden Warfare 2 will not run on the native Steam OS"),
    ("https://www.ea.com/en-gb/security/news/anticheat-progress-report", "Originally launched in September 2022 in FIFA 23"),
]
EVEN = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"', "\u00a0": " "})


def text(url: str, seen: dict[str, str]) -> str:
    if url not in seen:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; tgos-compat-matrix/1)"})
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))         # Epic's page sets one and asks again
        with opener.open(req, timeout=40) as r:
            raw = r.read().decode("utf-8", "replace")
        if "externalpost" in url:                                              # Steam's posts stand as escaped JSON in a tag, with marks in square brackets
            raw = re.sub(r"\[/?[a-z0-9*]+[^\]]*\]", " ", html.unescape(raw).replace("\\/", "/")).replace("<", " ")
        raw = raw.replace("\\u2019", "'").replace("\\u0027", "'").replace("\\n", " ").replace('\\"', '"')
        seen[url] = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).translate(EVEN).split())
    return seen[url]


def main() -> int:
    seen: dict[str, str] = {}
    missing = 0
    for url, quote in QUOTES:
        try:
            page = text(url, seen)
            found = " ".join(quote.split()) in page or re.sub(r"\s", "", quote) in re.sub(r"\s", "", page)
            said = "found" if found else "NOT FOUND"
        except OSError as e:
            found, said = False, f"not read ({e})"
        missing += not found
        print(f"{said:10} {url}\n           {quote}")
    print(f"\n{len(QUOTES) - missing} of {len(QUOTES)} quotations found")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
