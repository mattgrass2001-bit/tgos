#!/usr/bin/python3
"""Writes the two sets of colors for code and text in the editors: python3 editor.py ROOT   (ROOT is packaging/look/files)

KDE's editors, Files' preview and every other program with KSyntaxHighlighting choose a set by themselves: the one whose ground and whose selection are those of the
color scheme. So these two follow light and dark without a setting, and a person who has chosen another set keeps it. The colors are those of colors.py: few, and each
readable on every ground it can stand on (tests/test_look_programs.py).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from colors import DARK, LIGHT  # noqa: E402

# what a word of a program is -> its color in colors.py, and how it stands out
WORDS = {
    "Normal": "text", "Keyword": "link bold", "ControlFlow": "link bold", "Function": "visited", "Variable": "text", "Operator": "text", "BuiltIn": "visited", "Extension": "link bold", "Preprocessor": "warn",
    "Attribute": "link", "Char": "good", "SpecialChar": "warn", "String": "good", "VerbatimString": "good", "SpecialString": "good", "Import": "link", "DataType": "link", "DecVal": "warn", "BaseN": "warn", "Float": "warn",
    "Constant": "warn", "Comment": "mute", "Documentation": "mute", "Annotation": "mute", "CommentVar": "mute bold", "RegionMarker": "link", "Information": "link", "Warning": "warn", "Alert": "bad bold", "Error": "bad underline",
    "Others": "text",
}


def mix(ground, color, part):
    return "".join(f"{round(int(ground[i:i + 2], 16) * (1 - part) + int(color[i:i + 2], 16) * part):02x}" for i in (0, 2, 4))


def editor(c):
    """The grounds and lines of the page. The numbers stand on the page itself, not in a column of another color."""
    line, soft = mix(c["view"], c["text"], .10), mix(c["view"], c["text"], .20)
    found = mix(c["view"], c["warn"], .30)
    return {
        "BackgroundColor": c["view"], "IconBorder": c["view"], "CurrentLine": c["view2"], "Separator": c["view"], "LineNumbers": c["mute"], "CurrentLineNumber": c["text"], "TextSelection": c["select"],
        "CodeFolding": c["select2"], "BracketMatching": c["select2"], "IndentationLine": line, "TabMarker": soft, "WordWrapMarker": line, "SearchHighlight": found, "ReplaceHighlight": mix(c["view"], c["good"], .30),
        "SavedLines": c["good"], "ModifiedLines": c["warn"], "SpellChecking": c["bad"], "MarkBookmark": c["link"], "MarkBreakpointActive": c["bad"], "MarkBreakpointReached": c["warn"],
        "MarkBreakpointDisabled": c["mute"], "MarkExecution": c["mute"], "MarkWarning": c["warn"], "MarkError": c["bad"], "TemplateBackground": c["window"], "TemplatePlaceholder": c["select2"],
        "TemplateFocusedPlaceholder": c["select2"], "TemplateReadOnlyPlaceholder": c["window2"],
    }


def theme(c):
    styles = {}
    for word, how in WORDS.items():
        color, *more = how.split()
        styles[word] = {"text-color": f"#{c[color]}", "selected-text-color": "#ffffff", **{x: True for x in more}}
    return {"metadata": {"name": c["name"], "revision": 1, "license": "SPDX-License-Identifier: Apache-2.0", "copyright": ["The TGOS project. Written by packaging/look/draw/editor.py"]},
            "text-styles": styles, "editor-colors": {k: f"#{v}" for k, v in editor(c).items()}}


def main(root: Path):
    out = root / "usr/share/org.kde.syntax-highlighting/themes"
    out.mkdir(parents=True, exist_ok=True)
    for name, colors in (("tgos-light", LIGHT), ("tgos-dark", DARK)):
        (out / f"{name}.theme").write_text(json.dumps(theme(colors), indent=1) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
