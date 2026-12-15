#!/usr/bin/env python3
"""WS-UI design guard: no gradients/glow/emoji/hard-coded hex in components.

Also verifies WCAG contrast of the light/dark semantic token pairs defined by
the design spec. Run from the repo root: python scripts/check_ui_design.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
SKIP = {"node_modules", "dist"}
FORBIDDEN_WORDS = (
    "supercharge", "seamless", "unlock", "leverage", "magic",
    "game-changing", "revolutionary", "AI-powered",
)
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2705\u2726\u26A1\u269B\u26D1]")

HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")

# (foreground, background, minimum ratio, label) for both themes.
PAIRS = [
    ("#2b2622", "#faf7f2", 4.5, "light primary/body"),
    ("#5f564c", "#faf7f2", 4.5, "light secondary/body"),
    ("#766b5f", "#faf7f2", 4.5, "light tertiary/body"),
    ("#ffffff", "#1f7a6d", 4.5, "light white/accent"),
    ("#b83a2e", "#fffdf9", 4.5, "light critical/surface"),
    ("#8f6210", "#fffdf9", 4.5, "light warning/surface"),
    ("#2f6f9f", "#fffdf9", 4.5, "light notice/surface"),
    ("#2f7d4f", "#fffdf9", 4.5, "light passed/surface"),
    ("#f1ebe2", "#1c1916", 4.5, "dark primary/body"),
    ("#b9ae9f", "#1c1916", 4.5, "dark secondary/body"),
    ("#8f8579", "#1c1916", 4.5, "dark tertiary/body"),
    ("#0f1f1c", "#4fb3a3", 4.5, "dark ink/accent"),
    ("#ef7b6e", "#26221e", 4.5, "dark critical/surface"),
    ("#e0b04f", "#26221e", 4.5, "dark warning/surface"),
    ("#6fa8d6", "#26221e", 4.5, "dark notice/surface"),
    ("#7bc08f", "#26221e", 4.5, "dark passed/surface"),
]


def luminance(color: str) -> float:
    value = color.lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    channels = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]

    def linear(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(c) for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: str, bg: str) -> float:
    a, b = luminance(fg), luminance(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _files() -> list[Path]:
    return [
        p for p in UI.rglob("*")
        if p.is_file() and not any(part in SKIP for part in p.parts)
        and p.suffix in (".css", ".js", ".html")
    ]


def check() -> list[str]:
    problems: list[str] = []
    for path in _files():
        text = path.read_text(encoding="utf-8", errors="ignore")
        rel = path.relative_to(ROOT)
        if "gradient(" in text:
            problems.append(f"{rel}: gradient() found")
        for match in re.finditer(r"box-shadow\s*:\s*([^;]+);", text, re.I):
            blur = re.findall(r"(\d+(?:\.\d+)?)px", match.group(1))
            if blur and max(float(b) for b in blur) > 40:
                problems.append(f"{rel}: box-shadow blur over 40px")
        if EMOJI.search(text):
            problems.append(f"{rel}: emoji found")
        for word in FORBIDDEN_WORDS:
            if word.lower() in text.lower():
                problems.append(f"{rel}: forbidden marketing word '{word}'")
        is_component_css = path.suffix == ".css" and path.name != "tokens.css"
        if is_component_css:
            for hex_value in set(HEX.findall(text)):
                if hex_value.lower() not in ("#fff", "#000"):
                    problems.append(f"{rel}: hard-coded hex {hex_value}")
    for fg, bg, minimum, label in PAIRS:
        ratio = contrast(fg, bg)
        if ratio < minimum:
            problems.append(f"contrast {label}: {ratio:.2f} < {minimum}")
    main_js = (UI / "main.js").read_text(encoding="utf-8")
    package = (UI / "package.json").read_text(encoding="utf-8")
    if "@fontsource-variable/figtree" not in package:
        problems.append("Figtree font package missing")
    if "@fontsource-variable/estedad" not in package:
        problems.append("Estedad font package missing")
    if "@fontsource-variable/vazirmatn" not in package:
        problems.append("Vazirmatn font package missing")
    if "@fontsource-variable/figtree" not in main_js:
        problems.append("Figtree font not imported")
    if "@fontsource-variable/estedad" not in main_js:
        problems.append("Estedad font not imported")
    return problems


def main() -> int:
    problems = check()
    if problems:
        print(f"UI design guard: {len(problems)} problem(s)")
        for item in problems[:200]:
            print(" -", item)
        return 1
    print("UI design guard: clean (no gradients/glow/emoji/hard-coded hex; contrast OK)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
