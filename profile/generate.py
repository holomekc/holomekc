#!/usr/bin/env python3
"""Generate the static profile images (banner + tech strips, light & dark).

Usage: python profile/generate.py
Icons are fetched once from the Iconify API and embedded, so the README
does not depend on any external image service at view time.
"""
import json
import pathlib
import urllib.request

OUT = pathlib.Path(__file__).parent

THEMES = {
    "dark": dict(
        bg1="#0d1117", bg2="#121a2f", grid="#22304d", fg="#e6edf3", muted="#8b949e",
        accent="#58a6ff", accent2="#bc8cff", green="#3fb950", line="#3b4a6b",
        house="#9fb3d1", house_fill="#0f1729", win_off="#1a2338", win_on="#ffd166",
        glow_op="0.9", tile="#161b22", tile_stroke="#30363d", mono_fg="#e6edf3",
        night=True,
    ),
    "light": dict(
        bg1="#ffffff", bg2="#eaf1fb", grid="#d3deee", fg="#1f2328", muted="#57606a",
        accent="#0969da", accent2="#8250df", green="#1a7f37", line="#b3c1d8",
        house="#57606a", house_fill="#ffffff", win_off="#e6ecf5", win_on="#f9c74f",
        glow_op="0.45", tile="#f6f8fa", tile_stroke="#d0d7de", mono_fg="#24292f",
        night=False,
    ),
}

# The README always shows the dark variant; add "light" here to generate it too.
ACTIVE_THEMES = ["dark"]

SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"
MONO = "SFMono-Regular,Consolas,'Liberation Mono',Menlo,monospace"

HANDLE = "holomekc"
TITLE = "Hi, I'm Chris"
SUBTITLE = "Full-stack software engineer"
CHIPS = ["Java", "Quarkus", "AWS", "TypeScript", "Angular", "Rust"]
HOBBIES = "after hours: \U0001F3E0 smart home \u00b7 \U0001F3AE gaming"

# (label, iconify prefix, icon name, color or None for original colors, "fg" = theme text color)
TECH = [
    ("Java", "logos", "java", None), ("TypeScript", "logos", "typescript-icon", None),
    ("Rust", "simple-icons", "rust", "fg"), ("Go", "logos", "go", None),
    ("Python", "logos", "python", None), ("Bash", "simple-icons", "gnubash", "#4EAA25"),
    ("Quarkus", "logos", "quarkus-icon", None), ("Angular", "logos", "angular-icon", None),
    ("HTML", "logos", "html-5", None), ("CSS", "logos", "css-3", None),
    ("Sass", "logos", "sass", None), ("AWS", "mdi", "aws", "#FF9900"),
    ("Docker", "logos", "docker-icon", None), ("Git", "logos", "git-icon", None),
    ("GitHub", "simple-icons", "github", "fg"), ("Linux", "simple-icons", "linux", "fg"),
    ("Debian", "logos", "debian", None),
]
SMARTHOME = [
    ("Home Assistant", "simple-icons", "homeassistant", "#18BCF2"),
    ("ioBroker", "mdi", "iobroker", "#3399CC"),
    ("Node-RED", "simple-icons", "nodered", "#E03C3C"),
    ("MQTT", "simple-icons", "mqtt", "#A64CC9"),
    ("Tasmota", "simple-icons", "tasmota", "#1FA3EC"),
    ("ESP32", "simple-icons", "espressif", "#E7352C"),
    ("Raspberry Pi", "logos", "raspberry-pi", None),
]


def fetch_icons(items):
    by_prefix = {}
    for _, prefix, name, _ in items:
        by_prefix.setdefault(prefix, set()).add(name)
    icons = {}
    for prefix, names in by_prefix.items():
        url = f"https://api.iconify.design/{prefix}.json?icons={','.join(sorted(names))}"
        req = urllib.request.Request(url, headers={"User-Agent": "profile-generator/1.0"})
        with urllib.request.urlopen(req) as r:
            data = json.load(r)
        for name, icon in data["icons"].items():
            icons[(prefix, name)] = (
                icon["body"],
                icon.get("width", data.get("width", 24)),
                icon.get("height", data.get("height", 24)),
            )
        missing = names - set(data["icons"])
        if missing:
            raise SystemExit(f"missing icons in {prefix}: {missing}")
    return icons


def fill(template, t):
    for k, v in t.items():
        template = template.replace("@" + k + "@", str(v))
    return template


def banner(t):
    sub_w = len(SUBTITLE) * 12.1 + 4
    chips, x = [], 72
    for i, c in enumerate(CHIPS):
        w = len(c) * 7.8 + 22
        chips.append(
            f'<g class="chip" style="animation-delay:{3.0 + i * 0.15:.2f}s">'
            f'<rect x="{x:.0f}" y="222" width="{w:.0f}" height="28" rx="14" fill="none" stroke="@line@" stroke-width="1.5"/>'
            f'<text x="{x + w / 2:.0f}" y="241" text-anchor="middle" class="chiptxt">{c}</text></g>'
        )
        x += w + 8

    if t["night"]:
        pts = [(640, 40, 1.3), (700, 74, 1.0), (760, 28, 1.5), (822, 62, 1.1), (905, 32, 1.4),
               (965, 74, 1.0), (1012, 26, 1.2), (1082, 56, 1.0), (1185, 96, 1.2), (560, 24, 1.0)]
        sky = "".join(
            f'<circle class="star" cx="{x_}" cy="{y_}" r="{r}" fill="@fg@" style="animation-delay:{i * 0.6:.1f}s"/>'
            for i, (x_, y_, r) in enumerate(pts)
        )
        sky += '<circle cx="1150" cy="46" r="18" fill="#f5e7b2" mask="url(#moon)" opacity="0.95"/>'
    else:
        rays = "".join(
            f'<line x1="1150" y1="18" x2="1150" y2="11" transform="rotate({a} 1150 46)"/>' for a in range(0, 360, 45)
        )
        sky = ('<g class="sun"><circle cx="1150" cy="46" r="15" fill="#ffc83d"/>'
               f'<g stroke="#ffc83d" stroke-width="3" stroke-linecap="round">{rays}</g></g>')

    # code editor lines: (indent, width, color)
    code = [(0, 72, "@accent2@"), (12, 98, "@accent@"), (24, 60, "@green@"),
            (24, 84, "@muted@"), (12, 44, "@accent@"), (0, 26, "@accent2@")]
    code_svg = "".join(
        f'<rect class="cl" x="{614 + ind}" y="{156 + i * 14}" width="{w}" height="6" rx="3" fill="{c}" style="animation-delay:{i * 0.35:.2f}s"/>'
        for i, (ind, w, c) in enumerate(code)
    )

    lamps = [(858, 168, 42, 34, 0.0), (962, 168, 42, 34, 1.1), (858, 220, 42, 34, 2.2), (962, 220, 42, 34, 3.3)]
    windows = ""
    for x_, y_, w, h, d in lamps:
        windows += (
            f'<rect x="{x_}" y="{y_}" width="{w}" height="{h}" rx="3" fill="@win_off@"/>'
            f'<rect class="lamp" x="{x_}" y="{y_}" width="{w}" height="{h}" rx="3" fill="@win_on@" filter="url(#glow)" style="animation-delay:{d}s"/>'
            f'<path d="M{x_ + w / 2} {y_}v{h}M{x_} {y_ + h / 2}h{w}" stroke="@house@" stroke-width="2"/>'
            f'<rect x="{x_}" y="{y_}" width="{w}" height="{h}" rx="3" fill="none" stroke="@house@" stroke-width="2.5"/>'
        )

    def packets(path, color, dur, n):
        return "".join(
            f'<circle r="3.5" fill="{color}" opacity="0"><animateMotion dur="{dur}s" begin="{i * dur / n:.2f}s" repeatCount="indefinite">'
            f'<mpath xlink:href="#{path}"/></animateMotion>'
            f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.15;.85;1" dur="{dur}s" begin="{i * dur / n:.2f}s" repeatCount="indefinite"/></circle>'
            for i in range(n)
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1200 320" width="1200" height="320" role="img" aria-labelledby="t">
<title id="t">{TITLE} ({HANDLE}) – {SUBTITLE}</title>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="@bg1@"/><stop offset="1" stop-color="@bg2@"/></linearGradient>
<linearGradient id="title" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="@accent@"/><stop offset="1" stop-color="@accent2@"/></linearGradient>
<radialGradient id="halo" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="@accent@" stop-opacity="0.2"/><stop offset="1" stop-color="@accent@" stop-opacity="0"/></radialGradient>
<pattern id="dots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.1" fill="@grid@"/></pattern>
<linearGradient id="fadeL" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.15"/><stop offset="1" stop-color="#fff" stop-opacity="1"/></linearGradient>
<mask id="dotmask"><rect width="1200" height="320" fill="url(#fadeL)"/></mask>
<mask id="moon"><rect width="1200" height="320" fill="#fff"/><circle cx="1160" cy="39" r="17" fill="#000"/></mask>
<filter id="glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<clipPath id="c1"><rect class="type1" x="70" y="72" width="130" height="34"/></clipPath>
<clipPath id="c2"><rect class="type2" x="70" y="182" width="{sub_w:.0f}" height="30"/></clipPath>
<path id="p1" d="M770 184C796 184 798 150 824 150"/>
<path id="p2" d="M916 150C948 150 950 215 976 215"/>
</defs>
<style>
text{{font-family:{SANS}}}
.mono{{font-family:{MONO}}}
.chiptxt{{font-family:{SANS};font-size:13px;fill:@fg@}}
.lbl{{font-family:{MONO};font-size:11px;letter-spacing:2px;fill:@muted@}}
.type1,.type2{{transform-box:fill-box;transform-origin:left;animation:type 1s steps(8) .3s both}}
.type2{{animation:type 1.5s steps(28) 1.5s both}}
@keyframes type{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
.cursor{{animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.title{{animation:rise .8s ease-out 1.1s both}}
.chip,.hob{{transform-box:fill-box;transform-origin:center;animation:rise .5s ease-out both}}
@keyframes rise{{from{{opacity:0;transform:translateY(10px)}}to{{opacity:1;transform:none}}}}
.cl{{transform-box:fill-box;transform-origin:left;animation:code 7s ease-in-out infinite both}}
@keyframes code{{0%{{transform:scaleX(0)}}12%,82%{{transform:scaleX(1)}}92%,100%{{transform:scaleX(0)}}}}
.lamp{{opacity:0;animation:lamp 9s ease-in-out infinite}}
@keyframes lamp{{0%,100%{{opacity:0}}8%,60%{{opacity:@glow_op@}}68%{{opacity:0}}}}
.wifi path{{animation:pulse 2.4s ease-in-out infinite}}
.wifi path:nth-child(2){{animation-delay:.25s}}.wifi path:nth-child(3){{animation-delay:.5s}}
.cdot{{animation:pulse 1.8s ease-in-out infinite}}
@keyframes pulse{{0%,100%{{opacity:.15}}40%{{opacity:1}}}}
.star{{animation:twinkle 3.5s ease-in-out infinite}}
@keyframes twinkle{{0%,100%{{opacity:.25}}50%{{opacity:1}}}}
.sun{{transform-box:fill-box;transform-origin:center;animation:spin 30s linear infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.lamp{{opacity:@glow_op@}}}}
</style>
<rect width="1200" height="320" rx="18" fill="url(#bg)"/>
<rect width="1200" height="320" rx="18" fill="url(#dots)" mask="url(#dotmask)"/>
<circle cx="890" cy="180" r="300" fill="url(#halo)"/>
{sky}

<g clip-path="url(#c1)"><text x="72" y="98" class="mono" font-size="20" fill="@accent@">❯ whoami</text></g>
<rect class="cursor" x="178" y="82" width="10" height="20" fill="@accent@" opacity="0.8"/>
<text x="68" y="164" class="title" font-size="64" font-weight="700" fill="url(#title)" letter-spacing="-1">{TITLE}</text>
<g clip-path="url(#c2)"><text x="72" y="204" class="mono" font-size="20" fill="@muted@">{SUBTITLE}</text></g>
{''.join(chips)}
<text x="72" y="288" class="mono hob" font-size="15" fill="@muted@" style="animation-delay:4s">{HOBBIES}</text>

<use xlink:href="#p1" fill="none" stroke="@line@" stroke-width="2" stroke-dasharray="4 5"/>
<use xlink:href="#p2" fill="none" stroke="@line@" stroke-width="2" stroke-dasharray="4 5"/>

<rect x="600" y="118" width="170" height="128" rx="10" fill="@house_fill@" stroke="@line@" stroke-width="2"/>
<circle cx="615" cy="132" r="4" fill="#ff5f57"/><circle cx="628" cy="132" r="4" fill="#febc2e"/><circle cx="641" cy="132" r="4" fill="#28c840"/>
<line x1="600" y1="144" x2="770" y2="144" stroke="@line@" stroke-width="1.5"/>
{code_svg}
<text x="685" y="266" text-anchor="middle" class="lbl">CODE</text>

<path d="M822 168H918A24 24 0 0 0 914 121A34 34 0 0 0 852 112A26 26 0 0 0 822 168Z" fill="@house_fill@" stroke="@house@" stroke-width="3" stroke-linejoin="round"/>
<circle class="cdot" cx="856" cy="148" r="3.5" fill="@accent@"/>
<circle class="cdot" cx="871" cy="148" r="3.5" fill="@accent@" style="animation-delay:.3s"/>
<circle class="cdot" cx="886" cy="148" r="3.5" fill="@accent@" style="animation-delay:.6s"/>
<text x="870" y="190" text-anchor="middle" class="lbl">CLOUD</text>

<line x1="955" y1="268" x2="1170" y2="268" stroke="@line@" stroke-width="2" stroke-linecap="round"/>
<g transform="translate(1060 268) scale(0.8) translate(-930 -268)">
<rect x="985" y="96" width="18" height="40" fill="@house_fill@" stroke="@house@" stroke-width="3"/>
<rect x="840" y="150" width="180" height="118" fill="@house_fill@" stroke="@house@" stroke-width="3"/>
<path d="M824 153 930 84l106 69z" fill="@house_fill@" stroke="@house@" stroke-width="3" stroke-linejoin="round"/>
<circle cx="930" cy="126" r="10" fill="@win_off@" stroke="@house@" stroke-width="2.5"/>
<circle class="lamp" cx="930" cy="126" r="10" fill="@win_on@" filter="url(#glow)" style="animation-delay:4.4s"/>
{windows}
<rect x="911" y="214" width="38" height="54" rx="3" fill="@win_off@" stroke="@house@" stroke-width="2.5"/>
<circle cx="941" cy="243" r="2.5" fill="@house@"/>
<g class="wifi" fill="none" stroke="@accent@" stroke-width="3" stroke-linecap="round">
<path d="M922 66a11 11 0 0 1 16 0"/><path d="M915 58a21 21 0 0 1 30 0"/><path d="M908 50a31 31 0 0 1 44 0"/>
</g>
</g>
<text x="1060" y="290" text-anchor="middle" class="lbl">HOME</text>

{packets("p1", "@accent@", 2.4, 2)}
{packets("p2", "@green@", 2.4, 2)}
</svg>
"""
    return fill(svg, t)


def strip(t, heading, items, icons, per_row=9):
    tile, gap, label_h = 64, 18, 30
    width = 900
    rows = [items[i:i + per_row] for i in range(0, len(items), per_row)]
    height = 44 + len(rows) * (tile + label_h + 12)
    parts = []
    n = 0
    for r, row in enumerate(rows):
        row_w = len(row) * (tile + gap) - gap
        x0 = (width - row_w) / 2
        y = 44 + r * (tile + label_h + 12)
        for c, (label, prefix, name, color) in enumerate(row):
            body, iw, ih = icons[(prefix, name)]
            x = x0 + c * (tile + gap)
            col = t["mono_fg"] if color == "fg" else color
            style = f' style="color:{col}"' if col else ""
            parts.append(
                f'<g class="t" style="animation-delay:{n * 0.05:.2f}s">'
                f'<rect x="{x:.0f}" y="{y}" width="{tile}" height="{tile}" rx="16" fill="@tile@" stroke="@tile_stroke@"/>'
                f'<svg x="{x + 14:.0f}" y="{y + 14}" width="36" height="36" viewBox="0 0 {iw} {ih}"{style}>{body}</svg>'
                f'<text x="{x + tile / 2:.0f}" y="{y + tile + 20}" text-anchor="middle" class="lbl">{label}</text></g>'
            )
            n += 1
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{heading}">
<style>
.h{{font-family:{MONO};font-size:13px;letter-spacing:3px;fill:@accent@}}
.lbl{{font-family:{SANS};font-size:12px;fill:@muted@}}
.t{{transform-box:fill-box;transform-origin:center;animation:pop .45s ease-out both}}
@keyframes pop{{from{{opacity:0;transform:translateY(8px) scale(.96)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<text x="{width / 2:.0f}" y="22" text-anchor="middle" class="h">{heading}</text>
{''.join(parts)}
</svg>
"""
    return fill(svg, t)


def main():
    icons = fetch_icons(TECH + SMARTHOME)
    for name in ACTIVE_THEMES:
        t = THEMES[name]
        (OUT / f"banner-{name}.svg").write_text(banner(t), encoding="utf-8", newline="\n")
        (OUT / f"tech-{name}.svg").write_text(strip(t, "LANGUAGES &amp; TOOLS", TECH, icons), encoding="utf-8", newline="\n")
        (OUT / f"smarthome-{name}.svg").write_text(strip(t, "SMART HOME", SMARTHOME, icons), encoding="utf-8", newline="\n")
    print("generated", sorted(p.name for p in OUT.glob("*.svg")))


if __name__ == "__main__":
    main()
