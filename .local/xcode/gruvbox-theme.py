#!/usr/bin/env python3
"""gruvbox-theme.py - builds the Xcode theme "Gruvbox Dark.xcworkspacecolortheme" next to this file.

Tracked in ~/.dotfiles/.local/xcode/. dotfiles-guide (step 13) copies the generated theme into Xcode's theme
folder; this script only regenerates it: change a color below, run `python3 gruvbox-theme.py`, commit both.

Format: Xcode 27's workspace theme, JSON with OKLCH colors (lightness, chroma, hue in radians). Apple doesn't
document it; the structure follows the Xcode 27 Catppuccin theme (github.com/kylereddoch/catppuccin-xcode, MIT).
Colors: gruvbox dark, default (medium) contrast, github.com/morhetz/gruvbox, mapped like its vim highlight groups
(as in .vimrc).
"""
import json
import math
import os
import sys

P = {  # morhetz/gruvbox, dark mode
    "bg0": "#282828", "bg1": "#3c3836", "bg2": "#504945", "bg3": "#665c54",
    "fg1": "#ebdbb2", "fg4": "#a89984", "gray": "#928374",
    "red": "#fb4934", "green": "#b8bb26", "yellow": "#fabd2f", "blue": "#83a598",
    "purple": "#d3869b", "aqua": "#8ec07c", "orange": "#fe8019",
}

TOKENS = {  # Xcode token -> palette name (vim-gruvbox: Statement red, String green, Type yellow, ...)
    "plainText": "fg1",
    "comment": "gray", "commentEmphasized": "fg4",
    "markdown": "gray", "markdownEmphasized": "fg4",
    "keyword": "red", "keyword.attribute": "aqua",
    "string": "green", "string.regex": "orange",
    "number": "purple", "number.character": "purple",
    "link": "blue",
    "preprocessor": "aqua", "preprocessor.macro": "aqua", "preprocessor.macroSystem": "aqua",
    "typeDeclaration": "yellow", "memberDeclaration": "fg1",
    "projectType": "yellow", "projectType.class": "yellow", "projectType.type": "yellow",
    "projectMember": "blue", "projectMember.function": "green",
    "projectMember.constant": "purple", "projectMember.variable": "blue",
    "otherType": "yellow", "otherType.class": "yellow", "otherType.type": "yellow",
    "otherMember": "blue", "otherMember.function": "green",
    "otherMember.constant": "purple", "otherMember.variable": "blue",
    "insertionPointColor": "fg1", "invisibles": "bg3",
    "diffAddition": "green", "diffDeletion": "red", "debugger": "green",
}
WITH_OPACITY = {"selectedTextBackgroundColor": "bg2", "currentLineHighlight": "bg1"}
BACKGROUND, PRIMARY = "bg0", "orange"  # editor background; accent color


def oklch(hex_color):
    """sRGB hex -> (lightness, chroma, hue in radians), via OKLab."""
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    l = 0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2]
    m = 0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2]
    s = 0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
    bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(a, bb), math.atan2(bb, a) % (2 * math.pi)


def color(hex_color):
    L, C, h = oklch(hex_color)
    return {"chroma": {"exact": round(C, 12)}, "gamut": "sRGB", "hue": {"radians": round(h, 12)},
            "lightness": {"exact": round(L, 12)}, "opacity": 1}


def theme():
    overrides = {k: {"color": color(P[v])} for k, v in TOKENS.items()}
    overrides.update({k: {"colorWithOpacity": color(P[v])} for k, v in WITH_OPACITY.items()})
    return {"fileVersion": 1, "recipe": {
        "background": {"customColor": color(P[BACKGROUND])},
        "colorScheme": "dark",
        "palette": {"colorOverrides": overrides,
                    "primary": {"custom": color(P[PRIMARY])},
                    "secondary": {"custom": color(P[BACKGROUND])}},
    }}


if __name__ == "__main__":
    # self-check against the Catppuccin theme: its background #1E1E2E is stored as these values
    L, C, h = oklch("#1e1e2e")
    if (round(L, 9), round(C, 9), round(h, 9)) != (0.242866940, 0.030357354, 4.955181268):
        sys.exit("color conversion no longer matches Xcode's stored values")
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Gruvbox Dark.xcworkspacecolortheme")
    with open(out, "w") as f:
        json.dump(theme(), f, indent=2)
        f.write("\n")
    print(f"wrote {out}")
