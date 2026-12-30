"""
Generate a GitHub-style language card SVG from GitHub repositories.

Output: languages.svg (800 × 310 px, transparent around the cards, light/dark aware)
- Large card: languages of recently pushed repositories (headline + stacked bar)
- Small card: overall language distribution (ring)
- A language keeps the same color and pattern in both cards. Patterns tell apart
  languages whose GitHub colors are alike (e.g. Jupyter Notebook and MATLAB).

Note / 表記:
This script was created or updated with the assistance of an AI model.
このスクリプトは AI の支援により作成または更新されました。
"""

from __future__ import annotations
import html
import math
import os
import random
from collections import defaultdict
from datetime import datetime, timedelta

try:
    import requests as _requests
except ImportError:
    _requests = None

# ── paths ──────────────────────────────────────────────────────────────────────
GH_TOKEN = os.environ.get("GH_TOKEN")
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTPUT_SVG = os.path.join(REPO_ROOT, "languages.svg")

# ── settings ───────────────────────────────────────────────────────────────────
INCLUDE_FORKS = False
EXCLUDE_REPOS: list[str] = []

# ── language colors (GitHub Linguist) ──────────────────────────────────────────
LANG_COLORS: dict[str, str] = {
    "Python": "#3572A5",
    "Jupyter Notebook": "#DA5B0B",
    "Go": "#00ADD8",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "Java": "#b07219",
    "Kotlin": "#A97BFF",
    "Swift": "#F05138",
    "C": "#555555",
    "C++": "#f34b7d",
    "C#": "#7355dd",
    "MATLAB": "#e16737",
    "HTML": "#e34c26",
    "CSS": "#663399",
    "SCSS": "#c6538c",
    "Markdown": "#083fa1",
    "TeX": "#3D6117",
    "Ruby": "#701516",
    "PHP": "#4F5D95",
    "Rust": "#dea584",
    "R": "#198CE7",
    "Scala": "#c22d40",
    "Haskell": "#5e5086",
    "Lua": "#000080",
    "Elixir": "#8847B9",
    "F#": "#b845fc",
    "Perl": "#0298c3",
    "Dart": "#00B4AB",
    "Shell": "#89e051",
    "PowerShell": "#012456",
    "Batchfile": "#C1F12E",
    "Makefile": "#427819",
    "CMake": "#DA3434",
    "Dockerfile": "#384d54",
    "Julia": "#a270ba",
    "Fortran": "#4d41b1",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
    "Astro": "#ff5a03",
    "Cuda": "#3A4E3A",
    "Verilog": "#b2b7f8",
    "VHDL": "#adb2cb",
    "SystemVerilog": "#DAE1C2",
    "Assembly": "#6E4C13",
    "Processing": "#0096D8",
    "GLSL": "#5686a5",
    "Wolfram Language": "#dd1100",
    "Objective-C": "#438eff",
    "Zig": "#ec915c",
    "Nix": "#7e7eff",
    "Cython": "#fedf5b",
}
_FALLBACK_PALETTE = ["#1f9e89", "#d4a72c", "#bf3989", "#218bff", "#bc4c00", "#57ab5a"]
_OTHER = ("#a5aeb8", "#7d8590")  # light, dark

# ── patterns: (tile width, tile height, rotation, shape) ───────────────────────
# Shapes are drawn twice: a dark edge first, then white on top.
PATTERNS: dict[str, tuple[float, float, int, str]] = {
    "stripes":    (6, 6, 45, '<path d="M3,0V6"/>'),
    "dots":       (6, 6, 0, '<path d="M3,3h.01"/>'),
    "grid":       (6, 6, 0, '<path d="M0,3H6M3,0V6"/>'),
    "waves":      (8, 5, 0, '<path d="M-2,2.5Q0,.2 2,2.5T6,2.5T10,2.5"/>'),
    "verticals":  (4.5, 6, 0, '<path d="M2.25,0V6"/>'),
    "crosshatch": (6, 6, 45, '<path d="M0,3H6M3,0V6"/>'),
    "checker":    (6, 6, 0, '<path d="M0,1.5H3M3,4.5H6"/>'),
    "dashes":     (6, 8, -45, '<path d="M3,1V5"/>'),
    "horizontals": (6, 4.5, 0, '<path d="M0,2.25H6"/>'),
    "backslashes": (6, 6, -45, '<path d="M3,0V6"/>'),
}
_STROKES = {"dots": 2.6, "checker": 3, "grid": 1.1, "crosshatch": 1.1, "waves": 1.3}
# Fixed patterns; any other language takes the next unused one. "Other" stays plain.
LANG_PATTERNS: dict[str, str] = {
    "TeX": "verticals",
    "Jupyter Notebook": "dots",
    "C++": "grid",
    "Python": "waves",
    "MATLAB": "stripes",
}


def _top_items(counter: dict, n: int = 5) -> list[tuple[str, int]]:
    ranked = sorted(counter.items(), key=lambda x: x[1], reverse=True)
    top, rest = [], 0
    for lang, size in ranked:
        if lang != "Other" and len(top) < n:
            top.append((lang, size))
        else:
            rest += size
    if rest > 0:
        top.append(("Other", rest))
    return top


def _luminance(rgb: list[int]) -> float:
    lin = [c / 255 / 12.92 if c / 255 <= 0.03928 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _readable(color: str, surface: str, minimum: float) -> str:
    """Shift a color away from the surface until it reaches the contrast ratio."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    base = _luminance([int(surface[i:i + 2], 16) for i in (1, 3, 5)])
    target = 255 if base < 0.5 else 0
    for step in range(21):
        mixed = [round(c + (target - c) * step / 20) for c in rgb]
        hi, lo = sorted((_luminance(mixed), base), reverse=True)
        if (hi + 0.05) / (lo + 0.05) >= minimum:
            break
    return "#%02x%02x%02x" % tuple(mixed)


def _color_vars(langs: list[str]) -> tuple[dict[str, str], str, str]:
    """Give every language a CSS variable; return the mapping and both themes' values."""
    ref, light, dark, unknown = {}, [], [], 0
    for i, lang in enumerate(langs):
        ref[lang] = f"var(--c{i})"
        if lang == "Other":
            pair = _OTHER
        else:
            color = LANG_COLORS.get(lang)
            if color is None:
                color = _FALLBACK_PALETTE[unknown % len(_FALLBACK_PALETTE)]
                unknown += 1
            pair = (_readable(color, "#ffffff", 1.6), _readable(color, "#0d1117", 3.6))
        light.append(f"--c{i}: {pair[0]};")
        dark.append(f"--c{i}: {pair[1]};")
    return ref, " ".join(light), " ".join(dark)


def _assign_patterns(langs: list[str]) -> dict[str, str]:
    assigned = {lang: LANG_PATTERNS[lang] for lang in langs if lang in LANG_PATTERNS}
    free = [name for name in reversed(PATTERNS) if name not in assigned.values()]
    for lang in langs:
        if lang not in assigned and lang != "Other" and free:
            assigned[lang] = free.pop()
    return assigned


def _pattern_defs(names: list[str]) -> str:
    out = []
    for name in names:
        w, h, angle, shape = PATTERNS[name]
        width = _STROKES.get(name, 1.8)
        cap = ' stroke-linecap="round"' if name == "dots" else ""
        out.append(
            f'<pattern id="p-{name}" width="{w}" height="{h}" patternUnits="userSpaceOnUse" patternTransform="rotate({angle})">'
            f'<g fill="none"{cap}><g stroke="#000" stroke-opacity=".22" stroke-width="{width + .9:g}">{shape}</g>'
            f'<g stroke="#fff" stroke-opacity=".62" stroke-width="{width}">{shape}</g></g></pattern>'
        )
    return "".join(out)


# ── drawing ────────────────────────────────────────────────────────────────────
WIDTH, HEIGHT = 800, 310
MAIN = (8, 8, 500, 294)    # x, y, width, height
SIDE = (516, 8, 276, 294)


def _card(name: str, box: tuple[int, int, int, int], glow: tuple[int, int, int], color: str) -> str:
    x, y, w, h = box
    cx, cy, r = glow
    return (
        f'<radialGradient id="glow-{name}" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{r}">'
        f'<stop style="stop-color: {color}" stop-opacity="1"/><stop offset="1" style="stop-color: {color}" stop-opacity="0"/>'
        f'</radialGradient>'
        f'<rect class="card" x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" rx="6"/>'
        f'<rect class="glow-{name}" x="{x + 1}" y="{y + 1}" width="{w - 2}" height="{h - 2}" rx="5.5" fill="url(#glow-{name})"/>'
    )


def _text(x: float, y: float, text: str, cls: str, end: bool = False, extra: str = "") -> str:
    anchor = ' text-anchor="end"' if end else ""
    return f'<text x="{x:g}" y="{y:g}" class="{cls}"{anchor}{extra}>{html.escape(text)}</text>'


def _swatch(shape: str, color: str, pattern: str | None, paint: str = "fill") -> str:
    """Draw a shape in the language color, then its pattern on top."""
    out = shape.replace("/>", f' style="{paint}: {color}"/>')
    if pattern:
        out += shape.replace("/>", f' {paint}="url(#p-{pattern})"/>')
    return out


def _row(x: float, y: float, w: float, lang: str, share: float, color: str, pattern: str | None) -> str:
    name = lang if len(lang) <= 18 else lang[:17] + "…"
    return (
        _swatch(f'<rect x="{x:g}" y="{y - 11.5:g}" width="14" height="14" rx="3.5"/>', color, pattern)
        + _text(x + 22, y, name, "name")
        + _text(x + w, y, f"{share * 100:.1f}%", "muted", end=True)
    )


def _bar(x: float, y: float, w: float, h: float, shares: list[tuple[str, float]],
         colors: dict[str, str], patterns: dict[str, str]) -> str:
    """Stacked bar with a gap between languages."""
    out, pos = [f'<clipPath id="bar"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2:g}"/></clipPath>'], x
    out.append('<g clip-path="url(#bar)">')
    if not shares:
        out.append(f'<rect class="track" x="{x}" y="{y}" width="{w}" height="{h}"/>')
    for i, (lang, share) in enumerate(shares):
        gap = 2 if i < len(shares) - 1 else 0
        out.append(_swatch(
            f'<rect x="{pos:.2f}" y="{y}" width="{max(1, w * share - gap):.2f}" height="{h}"/>',
            colors[lang], patterns.get(lang),
        ))
        pos += w * share
    return "".join(out) + "</g>"


def _ring(cx: float, cy: float, r: float, thickness: float, shares: list[tuple[str, float]],
          colors: dict[str, str], patterns: dict[str, str]) -> str:
    """Ring drawn clockwise from 12 o'clock; the full circle is 100%."""
    if len(shares) <= 1:
        circle = f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke-width="{thickness}"/>'
        if not shares:
            return circle.replace("/>", ' class="track-line"/>')
        return _swatch(circle, colors[shares[0][0]], patterns.get(shares[0][0]), "stroke")
    point = lambda a: f"{cx + r * math.sin(a):.2f},{cy - r * math.cos(a):.2f}"
    out, angle = [], 0.0
    for lang, share in shares:
        sweep = 2 * math.pi * share
        gap = min(1.2 / r, sweep / 4)
        out.append(_swatch(
            f'<path d="M{point(angle + gap)}A{r},{r} 0 {int(sweep - 2 * gap > math.pi)} 1 {point(angle + sweep - gap)}" '
            f'fill="none" stroke-width="{thickness}"/>',
            colors[lang], patterns.get(lang), "stroke",
        ))
        angle += sweep
    return "".join(out)


def _squares(color: str) -> str:
    """Decorative contribution squares fading in toward the top-right corner."""
    rng = random.Random(8)  # fixed seed: the pattern never changes between runs
    out = []
    for col in range(15):
        for row in range(8):
            if rng.random() < (col + 4 - row) / 18:
                out.append(
                    f'<rect x="{289 + col * 14.2:.1f}" y="{22 + row * 14.2:.1f}" width="11.5" height="11.5" rx="2" '
                    f'opacity="{rng.choice([.16, .3, .5, .8])}"/>'
                )
    return f'<g style="fill: {color}">{"".join(out)}</g>'


def make_unified_svg(counts_all: dict, counts_recent: dict, outpath: str, days_back: int = 90) -> None:
    def to_shares(counts: dict) -> list[tuple[str, float]]:
        total = sum(counts.values())
        return [(lang, size / total) for lang, size in _top_items(counts)] if total else []

    overall, recent = to_shares(counts_all), to_shares(counts_recent)
    langs = list(dict.fromkeys([lang for lang, _ in overall + recent] + ["Other"]))
    colors, light_vars, dark_vars = _color_vars(langs)
    patterns = _assign_patterns(langs)

    def describe(shares: list[tuple[str, float]]) -> str:
        return ", ".join(f"{lang} {share * 100:.1f}%" for lang, share in shares) or "no data"

    desc = f"Last {days_back} days: {describe(recent)}. All time: {describe(overall)}."

    # ── recent languages: headline and stacked bar ──
    accent = colors[recent[0][0]] if recent else colors["Other"]
    main = [_card("main", MAIN, (430, 20, 330), accent), _squares(accent)]
    main.append(_text(32, 46, f"Last {days_back} days", "muted small"))
    headline = recent[0][0] if recent else "No activity"
    size = min(48, 390 / (0.62 * len(headline)))
    main.append(_text(31, 100, headline, "headline", extra=f' style="font-size: {size:.0f}px"'))
    if recent:
        main.append(_text(32, 130, f"{recent[0][1] * 100:.1f}%", "value"))
    main.append(_bar(32, 162, 452, 20, recent, colors, patterns))
    for i, (lang, share) in enumerate(recent):
        main.append(_row(32 + i % 2 * 236, 216 + i // 2 * 30, 216, lang, share, colors[lang], patterns.get(lang)))

    # ── overall languages: ring ──
    side = [_card("side", SIDE, (654, 86, 170), colors[overall[0][0]] if overall else colors["Other"])]
    side.append(_text(536, 46, "All time", "muted small"))
    side.append(_ring(654, 88, 45, 17, overall, colors, patterns))
    for i, (lang, share) in enumerate(overall):
        side.append(_row(536, 169 + i * 23.5, 236, lang, share, colors[lang], patterns.get(lang)))

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="t d">
<title id="t">Language distribution</title>
<desc id="d">{html.escape(desc)}</desc>
<style>
  :root {{ --fg: #1f2328; --muted: #59636e; --bg: #ffffff; --border: #d1d9e0; --track: #eff2f5; --glow: .3; {light_vars} }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --fg: #f0f6fc; --muted: #9198a1; --bg: #0d1117; --border: #3d444d; --track: #21262d; --glow: .46; {dark_vars} }}
  }}
  text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans", Helvetica, Arial, sans-serif; font-size: 14px; }}
  .card {{ fill: var(--bg); stroke: var(--border); }}
  .glow-main {{ opacity: var(--glow); }}
  .glow-side {{ opacity: calc(var(--glow) * .7); }}
  .track {{ fill: var(--track); }}
  .track-line {{ stroke: var(--track); }}
  .headline {{ font-weight: 700; letter-spacing: -.01em; fill: var(--fg); }}
  .value {{ font-size: 18px; font-weight: 600; fill: var(--fg); }}
  .name {{ font-weight: 600; fill: var(--fg); }}
  .muted {{ fill: var(--muted); }}
  .small {{ font-size: 13px; }}
</style>
<defs>{_pattern_defs(list(patterns.values()))}</defs>
{"".join(main)}
{"".join(side)}
</svg>
"""
    with open(outpath, "w", encoding="utf-8") as f:
        f.write(svg)

# ── GitHub API ─────────────────────────────────────────────────────────────────

def _gh_headers() -> dict:
    return {
        "Authorization": f"Bearer {GH_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

def _list_repos() -> list[dict]:
    req = _requests
    headers = _gh_headers()
    repos, page = [], 1
    while True:
        r = req.get(
            "https://api.github.com/user/repos",
            headers=headers,
            params={
                "per_page": 100,
                "page": page,
                "affiliation": "owner,collaborator,organization_member",
                "visibility": "all",
            },
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        if not data:
            break
        repos.extend(data)
        page += 1

    if not INCLUDE_FORKS:
        repos = [r for r in repos if not r.get("fork", False)]

    if EXCLUDE_REPOS:
        repos = [r for r in repos if r.get("full_name") not in EXCLUDE_REPOS]

    return repos

def _aggregate_languages(repos: list[dict]) -> dict:
    headers = _gh_headers()
    totals: dict = defaultdict(int)
    for repo in repos:
        fn = repo.get("full_name")
        if not fn:
            continue
        r = _requests.get(
            f"https://api.github.com/repos/{fn}/languages",
            headers=headers, timeout=30,
        )
        if r.status_code == 200:
            for lang, cnt in r.json().items():
                totals[lang] += cnt
    return dict(totals)

def fetch_all_repo_languages() -> dict:
    r = _requests.get("https://api.github.com/user", headers=_gh_headers(), timeout=30)
    r.raise_for_status()
    repos = _list_repos()
    return _aggregate_languages(repos)

def fetch_recent_repo_languages(days_back: int = 90) -> dict:
    repos = _list_repos()
    cutoff = datetime.utcnow() - timedelta(days=days_back)
    recent = []
    for repo in repos:
        pushed = repo.get("pushed_at", "")
        try:
            dt = datetime.fromisoformat(pushed.replace("Z", "+00:00"))
            if dt.replace(tzinfo=None) >= cutoff:
                recent.append(repo)
        except (ValueError, AttributeError):
            continue
    return _aggregate_languages(recent)

# ── Local fallback ─────────────────────────────────────────────────────────────

EXT_LANG: dict[str, str] = {
    ".py": "Python", ".pyw": "Python", ".ipynb": "Jupyter Notebook",
    ".go": "Go",
    ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript",
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".swift": "Swift", ".scala": "Scala",
    ".rb": "Ruby", ".rs": "Rust",
    ".cpp": "C++", ".cc": "C++", ".cxx": "C++",
    ".c": "C", ".h": "C/C++ Header", ".hpp": "C++ Header",
    ".cs": "C#", ".php": "PHP",
    ".dart": "Dart", ".lua": "Lua", ".r": "R", ".jl": "Julia",
    ".m": "MATLAB",
    ".hs": "Haskell", ".elm": "Elm",
    ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang", ".hrl": "Erlang",
    ".fs": "F#", ".fsx": "F#",
    ".f": "Fortran", ".f90": "Fortran", ".f95": "Fortran",
    ".pas": "Pascal",
    ".vb": "Visual Basic", ".groovy": "Groovy", ".coffee": "CoffeeScript",
    ".sol": "Solidity",
    ".vhd": "VHDL", ".vhdl": "VHDL", ".v": "Verilog", ".sv": "SystemVerilog",
    ".s": "Assembly", ".asm": "Assembly",
    ".lisp": "Lisp", ".cl": "Common Lisp", ".scm": "Scheme",
    ".ml": "OCaml", ".pl": "Perl",
    ".sql": "SQL",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell",
    ".ps1": "PowerShell",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS",
    ".md": "Markdown", ".xml": "XML", ".json": "JSON",
    ".yml": "YAML", ".yaml": "YAML", ".toml": "TOML",
    ".ini": "INI", ".txt": "Text", ".svg": "SVG",
    ".tex": "LaTeX", ".sty": "LaTeX", ".cls": "LaTeX", ".bib": "BibTeX",
}

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".github"}

def scan_bytes(root: str) -> dict:
    counts: dict = defaultdict(int)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            try:
                full = os.path.join(dirpath, fn)
                size = os.path.getsize(full)
            except OSError:
                continue
            ext = os.path.splitext(fn)[1].lower()
            lang = EXT_LANG.get(ext, "Other")
            counts[lang] += size
    return dict(counts)

# ── entry point ────────────────────────────────────────────────────────────────

DAYS_BACK = 60

if __name__ == "__main__":
    if GH_TOKEN and _requests is not None:
        print("Fetching language stats from GitHub API …")
        counts_all = fetch_all_repo_languages()
        counts_recent = fetch_recent_repo_languages(days_back=DAYS_BACK)
    else:
        print("GH_TOKEN not set or `requests` unavailable — scanning local repo …")
        counts_all = scan_bytes(REPO_ROOT)
        counts_recent = counts_all

    make_unified_svg(counts_all, counts_recent, OUTPUT_SVG, days_back=DAYS_BACK)
    print("Wrote", OUTPUT_SVG)