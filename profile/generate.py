#!/usr/bin/env python3
"""Generate the profile images: banner (by time of day), tech tiles,
project cards and the "recently shipped" timeline.

Usage (images are published to the "output" branch by .github/workflows/profile-assets.yml):
  python profile/generate.py [OUTDIR]            # banner for the current Berlin time
  python profile/generate.py OUTDIR --all-phases # banner-<phase>.svg for every phase

Icons and project data are fetched at generation time (Iconify, GitHub, npm)
and embedded, so viewing the README needs no external image service.
Set GITHUB_TOKEN to avoid GitHub API rate limits.
"""
import datetime as dt
from xml.sax.saxutils import escape
import json
import os
import pathlib
import sys
import urllib.request
from zoneinfo import ZoneInfo

# ---------------------------------------------------------------- content
USER = "holomekc"
TITLE = "Hi, I'm Chris"
PHRASES = [
    "Full-stack software engineer",
    "Smart-home tinkerer",
    "Uncharted & Witcher 3 fan",
    "Waiting for The Witcher 4…",
]
CHIPS = ["Java", "Quarkus", "AWS", "TypeScript", "Angular", "Rust"]
HOBBIES = "after hours: \U0001F3E0 smart home \u00b7 \U0001F3AE gaming"

# order = order on the profile: the accent sweep runs through the cards in this order
PROJECTS = [
    dict(repo="bosch-smart-home-bridge", title="bosch-smart-home-bridge", icon=("mdi", "api"), color="#bc8cff",
         npm="bosch-smart-home-bridge",
         desc="TypeScript library for the Bosch Smart Home Controller. Powers ioBroker.bshb."),
    dict(repo="ioBroker.bshb", title="ioBroker.bshb", icon=("mdi", "home-automation"), color="#58a6ff",
         npm="iobroker.bshb", desc="ioBroker adapter for the Bosch Smart Home Controller."),
    dict(repo="bshb-rs", title="bshb-rs", icon=("simple-icons", "rust"), color="#dea584", npm=None,
         desc="Rust library, MQTT bridge and native Home Assistant integration for the Bosch Smart Home Controller."),
    dict(repo="wism", title="wism", icon=("mdi", "radiator"), color="#ff8c42", npm=None,
         desc="Local, push-based bridge for WOLF heating gateways to MQTT and Home Assistant."),
    dict(repo="wiremock", title="wiremock", icon=("mdi", "monitor-dashboard"), color="#3fb950", npm=None,
         desc="WireMock with a web GUI: manage mappings, files and request journals in the browser."),
]
LANG_COLORS = {"Rust": "#dea584", "TypeScript": "#3178c6", "JavaScript": "#f1e05a", "Java": "#b07219",
               "Python": "#3572A5", "Go": "#00ADD8"}

# (label, iconify prefix, icon name, color or None for original colors)
TECH = [
    ("Java", "logos", "java", None), ("TypeScript", "logos", "typescript-icon", None),
    ("Rust", "simple-icons", "rust", "#e6edf3"), ("Go", "logos", "go", None),
    ("Python", "logos", "python", None), ("Bash", "simple-icons", "gnubash", "#4EAA25"),
    ("Quarkus", "logos", "quarkus-icon", None), ("Angular", "logos", "angular-icon", None),
    ("HTML", "logos", "html-5", None), ("CSS", "logos", "css-3", None),
    ("Sass", "logos", "sass", None), ("AWS", "mdi", "aws", "#FF9900"),
    ("Docker", "logos", "docker-icon", None), ("Git", "logos", "git-icon", None),
    ("GitHub", "simple-icons", "github", "#e6edf3"), ("Linux", "simple-icons", "linux", "#e6edf3"),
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
UI_ICONS = [("", "octicon", "star-16", None), ("", "octicon", "download-16", None),
            ("", "octicon", "tag-16", None), ("", "mdi", "router-wireless", None),
            ("", "mdi", "puzzle", None)] + [("", p["icon"][0], p["icon"][1], None) for p in PROJECTS]

# ---------------------------------------------------------------- style
SANS = "'Segoe UI',-apple-system,BlinkMacSystemFont,Helvetica,Arial,sans-serif"
MONO = "SFMono-Regular,Consolas,'Liberation Mono',Menlo,monospace"
T = dict(grid="#22304d", fg="#e6edf3", muted="#9aa5b4", accent="#58a6ff", accent2="#bc8cff",
         green="#3fb950", line="#3b4a6b", house="#9fb3d1", house_fill="#0f1729", win_off="#1a2338",
         win_on="#ffd166", tile="#161b22", tile_stroke="#30363d", card1="#111a2c", card2="#0d1117")

# Berlin local time -> phase. Each phase: sky gradient, sun/moon, stars, which lamps are on.
# Lamps: 0 upper-left, 1 upper-right, 2 lower-left, 3 lower-right, 4 attic.
PHASES = {
    "morning": dict(hours=range(6, 9), bg1="#101a35", bg2="#3d2747", glow="#ff9e7a",
                    body=("sun", 1158, 112, 16, "#ffb37a"), stars=3, lamps=dict(steady=[3, 1])),
    "day": dict(hours=range(9, 17), bg1="#0b2545", bg2="#13416b", glow="#7cc4ff",
                body=("sun", 1150, 46, 15, "#ffd166"), stars=0, lamps=dict(), clouds=True),
    "evening": dict(hours=range(17, 22), bg1="#171035", bg2="#4a1f3f", glow="#ff7b54",
                    body=("sun", 1165, 128, 20, "#ff8c42"), stars=4, lamps=dict(cycle=[2, 3, 0, 1, 4])),
    "night": dict(hours=list(range(22, 24)) + list(range(0, 6)), bg1="#0d1117", bg2="#121a2f",
                  glow="#58a6ff", body=("moon", 1150, 46, 18, "#f5e7b2"), stars=10, lamps=dict(tv=[2])),
}


def phase_now():
    try:
        tz = ZoneInfo("Europe/Berlin")
    except Exception:  # Windows without tzdata: CET is close enough
        tz = dt.timezone(dt.timedelta(hours=1))
    hour = dt.datetime.now(tz).hour
    return next(name for name, p in PHASES.items() if hour in p["hours"])


# ---------------------------------------------------------------- data
def get_json(url, github=False):
    headers = {"User-Agent": "profile-generator/1.0"}
    if github and os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return json.load(r)


def fetch_icons(items):
    by_prefix = {}
    for _, prefix, name, _ in items:
        by_prefix.setdefault(prefix, set()).add(name)
    icons = {}
    for prefix, names in by_prefix.items():
        data = get_json(f"https://api.iconify.design/{prefix}.json?icons={','.join(sorted(names))}")
        for name, icon in data["icons"].items():
            # Iconify leaves the size out when it is 16 (octicon)
            icons[(prefix, name)] = (icon["body"], icon.get("width", data.get("width", 16)),
                                     icon.get("height", data.get("height", 16)))
        missing = names - set(data["icons"])
        if missing:
            raise SystemExit(f"missing icons in {prefix}: {missing}")
    return icons


def fetch_projects():
    for p in PROJECTS:
        repo = get_json(f"https://api.github.com/repos/{USER}/{p['repo']}", github=True)
        p["stars"], p["lang"] = repo["stargazers_count"], repo["language"]
        rel = get_json(f"https://api.github.com/repos/{USER}/{p['repo']}/releases?per_page=1", github=True)
        p["version"] = rel[0]["tag_name"] if rel else None
        if p["npm"]:
            p["downloads"] = get_json(f"https://api.npmjs.org/downloads/point/last-month/{p['npm']}")["downloads"]


def fetch_releases(limit=4, per_repo=2):
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=540)
    repos = get_json(f"https://api.github.com/users/{USER}/repos?per_page=100&sort=pushed", github=True)
    out = []
    for r in repos:
        if r["fork"] or r["archived"] or dt.datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00")) < since:
            continue
        for rel in get_json(f"https://api.github.com/repos/{USER}/{r['name']}/releases?per_page={per_repo}", github=True):
            if not rel["draft"] and not rel["prerelease"]:
                out.append((rel["published_at"], r["name"], rel["tag_name"]))
    return sorted(out, reverse=True)[:limit]


# ---------------------------------------------------------------- helpers
def fill(template, values):
    for k, v in values.items():
        template = template.replace("@" + k + "@", str(v))
    return template


def icon_svg(icons, key, x, y, size, color=None):
    body, w, h = icons[key]
    style = f' style="color:{color}"' if color else ""
    return f'<svg x="{x:.0f}" y="{y:.0f}" width="{size}" height="{size}" viewBox="0 0 {w} {h}"{style}>{body}</svg>'


def human(n):
    return f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def wrap(text, width):
    lines, cur = [], ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur]


# ---------------------------------------------------------------- banner
def subtitle_svg():
    period, n = 4.0, len(PHRASES)
    total = period * n
    css, els = [], []
    for k, text in enumerate(PHRASES):
        s = k * period
        a, b, c, d = (s / total * 100, (s + 1.3) / total * 100, (s + 3.2) / total * 100, (s + 3.8) / total * 100)
        chars = len(text)
        css.append(
            f"@keyframes sub{k}{{0%{{transform:scaleX(0)}}"
            f"{a:.2f}%{{transform:scaleX(0);animation-timing-function:steps({chars})}}"
            f"{b:.2f}%{{transform:scaleX(1)}}"
            f"{c:.2f}%{{transform:scaleX(1);animation-timing-function:steps({chars})}}"
            f"{d:.2f}%,100%{{transform:scaleX(0)}}}}"
            f".sc{k}{{animation:sub{k} {total:.0f}s 1.5s infinite both}}"
        )
        els.append(
            f'<clipPath id="sc{k}"><rect class="type sc{k}" x="70" y="182" width="{chars * 12.1 + 4:.0f}" height="30"/></clipPath>'
            f'<g clip-path="url(#sc{k})" class="subtxt s{k}"><text x="72" y="204" class="mono" font-size="20" fill="@muted@">{escape(text)}</text></g>'
        )
    return "".join(css), "".join(els)


def banner(phase_name):
    ph = PHASES[phase_name]
    chips, x = [], 72
    for i, c in enumerate(CHIPS):
        w = len(c) * 7.8 + 22
        chips.append(
            f'<g class="chip" style="animation-delay:{3.0 + i * 0.15:.2f}s">'
            f'<rect x="{x:.0f}" y="222" width="{w:.0f}" height="28" rx="14" fill="#0d1117" fill-opacity="0.35" stroke="@line@" stroke-width="1.5"/>'
            f'<text x="{x + w / 2:.0f}" y="241" text-anchor="middle" class="chiptxt">{c}</text></g>'
        )
        x += w + 8

    star_pts = [(640, 40, 1.3), (700, 74, 1.0), (760, 28, 1.5), (822, 62, 1.1), (905, 32, 1.4),
                (965, 74, 1.0), (1012, 26, 1.2), (1082, 56, 1.0), (1185, 96, 1.2), (560, 24, 1.0)]
    sky = "".join(
        f'<circle class="star" cx="{x_}" cy="{y_}" r="{r}" fill="@fg@" style="animation-delay:{i * 0.6:.1f}s"/>'
        for i, (x_, y_, r) in enumerate(star_pts[:ph["stars"]])
    )
    kind, bx, by, br, bcol = ph["body"]
    sky += f'<circle cx="{bx}" cy="{by}" r="{br * 4}" fill="url(#bodyglow)"/>'
    if kind == "moon":
        sky += f'<circle cx="{bx}" cy="{by}" r="{br}" fill="{bcol}" mask="url(#moon)" opacity="0.95"/>'
    else:
        rays = "".join(
            f'<line x1="{bx}" y1="{by - br - 13}" x2="{bx}" y2="{by - br - 6}" transform="rotate({a} {bx} {by})"/>'
            for a in range(0, 360, 45)
        )
        sky += (f'<g class="sun"><circle cx="{bx}" cy="{by}" r="{br}" fill="{bcol}"/>'
                f'<g stroke="{bcol}" stroke-width="3" stroke-linecap="round">{rays}</g></g>')
    if ph.get("clouds"):
        cloud = "M0 20h56a12 12 0 0 0-4-23 17 17 0 0 0-31-5A13 13 0 0 0 0 20z"
        sky += (f'<g class="drift" style="animation-duration:70s"><path d="{cloud}" transform="translate(640 40)" fill="#fff" opacity="0.10"/></g>'
                f'<g class="drift" style="animation-duration:95s;animation-delay:-40s"><path d="{cloud}" transform="translate(760 70) scale(0.7)" fill="#fff" opacity="0.08"/></g>')

    code = [(0, 72, "@accent2@"), (12, 98, "@accent@"), (24, 60, "@green@"),
            (24, 84, "@muted@"), (12, 44, "@accent@"), (0, 26, "@accent2@")]
    code_svg = "".join(
        f'<rect class="cl" x="{614 + ind}" y="{156 + i * 14}" width="{w}" height="6" rx="3" fill="{c}" style="animation-delay:{i * 0.35:.2f}s"/>'
        for i, (ind, w, c) in enumerate(code)
    )

    lamp_geo = [("rect", 858, 168, 42, 34), ("rect", 962, 168, 42, 34), ("rect", 858, 220, 42, 34),
                ("rect", 962, 220, 42, 34), ("circle", 930, 126, 10, 0)]
    modes = ph["lamps"]

    def lamp(i, cls, color, style=""):
        g = lamp_geo[i]
        if g[0] == "circle":
            return f'<circle class="{cls}" cx="{g[1]}" cy="{g[2]}" r="{g[3]}" fill="{color}" filter="url(#glow)" style="{style}"/>'
        return f'<rect class="{cls}" x="{g[1]}" y="{g[2]}" width="{g[3]}" height="{g[4]}" rx="3" fill="{color}" filter="url(#glow)" style="{style}"/>'

    lights = ""
    for i in modes.get("steady", []):
        lights += lamp(i, "steady", "@win_on@")
    for n, i in enumerate(modes.get("cycle", [])):
        lights += lamp(i, "lampon", "@win_on@", f"animation-delay:{0.8 + n * 0.7:.1f}s")
    for i in modes.get("tv", []):
        lights += lamp(i, "tv", "#7aa2ff")

    frames = ""
    for g in lamp_geo[:4]:
        _, x_, y_, w, h = g
        frames += (f'<path d="M{x_ + w / 2} {y_}v{h}M{x_} {y_ + h / 2}h{w}" stroke="@house@" stroke-width="2"/>'
                   f'<rect x="{x_}" y="{y_}" width="{w}" height="{h}" rx="3" fill="none" stroke="@house@" stroke-width="2.5"/>')
    panes = "".join(f'<rect x="{g[1]}" y="{g[2]}" width="{g[3]}" height="{g[4]}" rx="3" fill="@win_off@"/>' for g in lamp_geo[:4])

    def packets(path, color, dur, n):
        return "".join(
            f'<circle r="3.5" fill="{color}" opacity="0"><animateMotion dur="{dur}s" begin="{i * dur / n:.2f}s" repeatCount="indefinite">'
            f'<mpath xlink:href="#{path}"/></animateMotion>'
            f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.15;.85;1" dur="{dur}s" begin="{i * dur / n:.2f}s" repeatCount="indefinite"/></circle>'
            for i in range(n)
        )

    sub_css, sub_els = subtitle_svg()
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1200 320" width="1200" height="320" role="img" aria-labelledby="t">
<title id="t">{escape(TITLE)} ({USER}) – {escape(PHRASES[0])}</title>
<defs>
<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="@bg1@"/><stop offset="1" stop-color="@bg2@"/></linearGradient>
<linearGradient id="title" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="@accent@"/><stop offset="1" stop-color="@accent2@"/></linearGradient>
<radialGradient id="halo" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="@glow@" stop-opacity="0.18"/><stop offset="1" stop-color="@glow@" stop-opacity="0"/></radialGradient>
<radialGradient id="bodyglow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="{bcol}" stop-opacity="0.35"/><stop offset="1" stop-color="{bcol}" stop-opacity="0"/></radialGradient>
<pattern id="dots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.1" fill="@grid@"/></pattern>
<linearGradient id="fadeL" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0.15"/><stop offset="1" stop-color="#fff" stop-opacity="1"/></linearGradient>
<mask id="dotmask"><rect width="1200" height="320" fill="url(#fadeL)"/></mask>
<mask id="moon"><rect width="1200" height="320" fill="#fff"/><circle cx="{bx + 10}" cy="{by - 7}" r="{br - 1}" fill="#000"/></mask>
<filter id="glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<clipPath id="c1"><rect class="type type1" x="70" y="72" width="130" height="34"/></clipPath>
<path id="p1" d="M770 184C796 184 798 150 824 150"/>
<path id="p2" d="M916 150C948 150 950 215 976 215"/>
</defs>
<style>
text{{font-family:{SANS}}}
.mono{{font-family:{MONO}}}
.chiptxt{{font-family:{SANS};font-size:13px;fill:@fg@}}
.lbl{{font-family:{MONO};font-size:11px;letter-spacing:2px;fill:@muted@}}
.type{{transform-box:fill-box;transform-origin:left}}
.type1{{animation:type 1s steps(8) .3s both}}
@keyframes type{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}
{sub_css}
.cursor{{animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.title{{animation:rise .8s ease-out 1.1s both}}
.chip,.hob{{transform-box:fill-box;transform-origin:center;animation:rise .5s ease-out both}}
@keyframes rise{{from{{opacity:0;transform:translateY(10px)}}to{{opacity:1;transform:none}}}}
.cl{{transform-box:fill-box;transform-origin:left;animation:code 7s ease-in-out infinite both}}
@keyframes code{{0%{{transform:scaleX(0)}}12%,82%{{transform:scaleX(1)}}92%,100%{{transform:scaleX(0)}}}}
.steady{{opacity:.85}}
.lampon{{animation:lampon .6s ease-out both}}
@keyframes lampon{{from{{opacity:0}}to{{opacity:.85}}}}
.tv{{animation:tv 2.6s steps(1) infinite}}
@keyframes tv{{0%{{opacity:.55;fill:#7aa2ff}}12%{{opacity:.9}}25%{{opacity:.6;fill:#a78bfa}}38%{{opacity:1}}50%{{opacity:.7;fill:#6ee7f9}}63%{{opacity:.95}}76%{{opacity:.5;fill:#7aa2ff}}88%{{opacity:.85}}}}
.wifi path{{animation:pulse 2.4s ease-in-out infinite}}
.wifi path:nth-child(2){{animation-delay:.25s}}.wifi path:nth-child(3){{animation-delay:.5s}}
.cdot{{animation:pulse 1.8s ease-in-out infinite}}
@keyframes pulse{{0%,100%{{opacity:.15}}40%{{opacity:1}}}}
.star{{animation:twinkle 3.5s ease-in-out infinite}}
@keyframes twinkle{{0%,100%{{opacity:.25}}50%{{opacity:1}}}}
.sun{{transform-box:fill-box;transform-origin:center;animation:spin 40s linear infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
.drift{{animation:drift linear infinite}}
@keyframes drift{{from{{transform:translateX(-120px)}}to{{transform:translateX(620px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}.subtxt:not(.s0){{display:none}}.lampon{{opacity:.85}}}}
</style>
<rect width="1200" height="320" rx="18" fill="url(#bg)"/>
<rect width="1200" height="320" rx="18" fill="url(#dots)" mask="url(#dotmask)"/>
<circle cx="890" cy="180" r="300" fill="url(#halo)"/>
{sky}

<g clip-path="url(#c1)"><text x="72" y="98" class="mono" font-size="20" fill="@accent@">❯ whoami</text></g>
<rect class="cursor" x="178" y="82" width="10" height="20" fill="@accent@" opacity="0.8"/>
<text x="68" y="164" class="title" font-size="64" font-weight="700" fill="url(#title)" letter-spacing="-1">{TITLE}</text>
{sub_els}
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
{panes}
{lights}
{frames}
<circle cx="930" cy="126" r="10" fill="none" stroke="@house@" stroke-width="2.5"/>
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
    return fill(svg, {**T, **{k: v for k, v in ph.items() if isinstance(v, str)}})


# ---------------------------------------------------------------- tiles
def strip(heading, items, icons, per_row=9):
    tile, gap, label_h, width = 64, 18, 30, 900
    rows = [items[i:i + per_row] for i in range(0, len(items), per_row)]
    height = 44 + len(rows) * (tile + label_h + 12)
    parts, n = [], 0
    for r, row in enumerate(rows):
        x0 = (width - (len(row) * (tile + gap) - gap)) / 2
        y = 44 + r * (tile + label_h + 12)
        for c, (label, prefix, name, color) in enumerate(row):
            x = x0 + c * (tile + gap)
            parts.append(
                f'<g class="t" style="animation-delay:{n * 0.05:.2f}s">'
                f'<rect x="{x:.0f}" y="{y}" width="{tile}" height="{tile}" rx="16" fill="@tile@" stroke="@tile_stroke@"/>'
                + icon_svg(icons, (prefix, name), x + 14, y + 14, 36, color) +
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
    return fill(svg, T)


# ---------------------------------------------------------------- project cards
# Accent sweep: one light runs through all cards in turn. A card's bar enters when the previous
# card's bar reaches its right edge (one slot); crossing a card takes 1.5 slots (bar 160 px, card 320 px).
SWEEP_SLOT, SWEEP_PAUSE = 1.0, 2.0


def card(p, icons, index):
    w, h = 320, 184
    period = len(PROJECTS) * SWEEP_SLOT + SWEEP_PAUSE
    travel = 1.5 * SWEEP_SLOT / period * 100
    title_size = 19 if len(p["title"]) <= 18 else 15
    desc = "".join(
        f'<text x="20" y="{86 + i * 18}" class="desc">{line}</text>' for i, line in enumerate(wrap(p["desc"], 40)[:3])
    )
    stats, x = [], 20
    def stat(icon, text):
        nonlocal x
        s = icon_svg(icons, ("octicon", icon), x, 153, 14, "@muted@") + f'<text x="{x + 19}" y="164" class="stat">{text}</text>'
        x += 19 + len(text) * 7.4 + 16
        return s
    stats.append(stat("star-16", str(p["stars"])))
    if p.get("downloads") is not None:
        stats.append(stat("download-16", human(p["downloads"]) + "/mo"))
    if p.get("version"):
        stats.append(stat("tag-16", p["version"]))
    lang = p.get("lang") or ""
    lang_svg = (f'<circle cx="{w - 20 - len(lang) * 6 - 11}" cy="160" r="5" fill="{LANG_COLORS.get(lang, "#8b949e")}"/>'
                f'<text x="{w - 20}" y="164" text-anchor="end" class="stat">{lang}</text>') if lang else ""
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{p['title']}: {p['desc']}">
<defs>
<linearGradient id="cbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="@card1@"/><stop offset="1" stop-color="@card2@"/></linearGradient>
<linearGradient id="sweep" x1="0" x2="1"><stop offset="0" stop-color="{p['color']}" stop-opacity="0"/><stop offset=".5" stop-color="{p['color']}"/><stop offset="1" stop-color="{p['color']}" stop-opacity="0"/></linearGradient>
<radialGradient id="cglow" cx="1" cy="0" r="1"><stop offset="0" stop-color="{p['color']}" stop-opacity="0.18"/><stop offset="1" stop-color="{p['color']}" stop-opacity="0"/></radialGradient>
<clipPath id="cc"><rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="14"/></clipPath>
</defs>
<style>
.ttl{{font-family:{SANS};font-weight:700;fill:@fg@}}
.desc{{font-family:{SANS};font-size:13px;fill:@muted@}}
.stat{{font-family:{SANS};font-size:12.5px;fill:@muted@}}
.sw{{animation:sw {period}s linear {index * SWEEP_SLOT:.1f}s infinite both}}
@keyframes sw{{0%{{transform:translateX(-160px)}}{travel:.1f}%{{transform:translateX({w}px)}}100%{{transform:translateX({w}px)}}}}
.in{{animation:in .6s ease-out {0.15 + index * 0.15:.2f}s both}}
@keyframes in{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<g class="in">
<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="14" fill="url(#cbg)" stroke="@tile_stroke@" stroke-width="1.5"/>
<g clip-path="url(#cc)">
<rect width="{w}" height="{h}" fill="url(#cglow)"/>
<rect class="sw" x="0" y="0" width="160" height="3" fill="url(#sweep)"/>
</g>
<rect x="20" y="22" width="36" height="36" rx="10" fill="{p['color']}" fill-opacity="0.14" stroke="{p['color']}" stroke-opacity="0.5"/>
{icon_svg(icons, p['icon'], 27, 29, 22, p['color'])}
<text x="68" y="{46 if title_size == 19 else 45}" class="ttl" font-size="{title_size}">{p['title']}</text>
{desc}
<line x1="20" y1="140" x2="{w - 20}" y2="140" stroke="@tile_stroke@"/>
{''.join(stats)}
{lang_svg}
</g>
</svg>
"""
    return fill(svg, T)


# ---------------------------------------------------------------- recently shipped
def shipped(releases):
    width, height = 900, 150
    n = len(releases)
    x0, x1 = 110, width - 110
    step = (x1 - x0) / max(n - 1, 1)
    items = []
    releases = list(reversed(releases))  # time runs left -> right, newest on the right
    last = n - 1
    for i, (date, repo, tag) in enumerate(releases):
        x = x0 + i * step
        d = dt.datetime.fromisoformat(date.replace("Z", "+00:00")).strftime("%d %b %Y")
        items.append(
            f'<g class="pt" style="animation-delay:{0.4 + i * 0.25:.2f}s">'
            f'<circle cx="{x:.0f}" cy="70" r="{9 if i == last else 7}" fill="@card2@" stroke="{"@green@" if i == last else "@accent@"}" stroke-width="3"/>'
            + (f'<circle class="ping" cx="{x:.0f}" cy="70" r="9" fill="none" stroke="@green@" stroke-width="2"/>' if i == last else "")
            + f'<text x="{x:.0f}" y="44" text-anchor="middle" class="date">{d}</text>'
            f'<text x="{x:.0f}" y="104" text-anchor="middle" class="repo">{repo}</text>'
            f'<text x="{x:.0f}" y="124" text-anchor="middle" class="tag">{tag}</text></g>'
        )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Recently shipped: {', '.join(f'{r} {t}' for _, r, t in releases)}">
<style>
.h{{font-family:{MONO};font-size:13px;letter-spacing:3px;fill:@accent@}}
.date{{font-family:{MONO};font-size:12px;fill:@muted@}}
.repo{{font-family:{SANS};font-size:14px;font-weight:600;fill:@fg@}}
.tag{{font-family:{MONO};font-size:12px;fill:@accent2@}}
.ln{{stroke-dasharray:{x1 - x0 + 80:.0f};animation:draw 1.2s ease-out both}}
@keyframes draw{{from{{stroke-dashoffset:{x1 - x0 + 80:.0f}}}to{{stroke-dashoffset:0}}}}
.pt{{animation:in .5s ease-out both}}
@keyframes in{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:none}}}}
.ping{{transform-box:fill-box;transform-origin:center;animation:ping 2s ease-out infinite}}
@keyframes ping{{from{{transform:scale(1);opacity:.9}}to{{transform:scale(2.4);opacity:0}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<text x="{width / 2:.0f}" y="16" text-anchor="middle" class="h">RECENTLY SHIPPED</text>
<line class="ln" x1="{x0 - 40}" y1="70" x2="{x1 + 40}" y2="70" stroke="@line@" stroke-width="2"/>
<path class="pt" style="animation-delay:1.2s" d="M{x1 + 40} 64 L{x1 + 50} 70 L{x1 + 40} 76" fill="none" stroke="@line@" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
{''.join(items)}
</svg>
"""
    return fill(svg, T)


# ---------------------------------------------------------------- Bosch ecosystem
BOSCH = "#ff5c6c"


def eco_node(icons, x, y, w, label, sub, icon, color, delay):
    tint = None if icon[0] == "logos" else color
    return (f'<g class="nd" style="animation-delay:{delay}s">'
            f'<rect x="{x}" y="{y}" width="{w}" height="46" rx="12" fill="@card1@" stroke="{color}" stroke-opacity=".7" stroke-width="1.5"/>'
            f'<rect x="{x + 10}" y="{y + 9}" width="28" height="28" rx="8" fill="{color}" fill-opacity=".14"/>'
            + icon_svg(icons, icon, x + 15, y + 14, 18, tint)
            + f'<text x="{x + 48}" y="{y + (21 if sub else 28)}" class="nl">{label}</text>'
            f'<text x="{x + 48}" y="{y + 37}" class="ns">{sub}</text></g>')


def eco_flow(d, color, dur, delay):
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-opacity=".35" stroke-width="2"/>'
            f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" stroke-dasharray="6 14" class="fl" style="animation-duration:{dur}s"/>'
            f'<circle r="4" fill="{color}"><animateMotion dur="{dur * 1.6:.1f}s" begin="{delay}s" repeatCount="indefinite" path="{d}"/></circle>')


def ecosystem(icons):
    """One controller, two stacks: the TypeScript line for ioBroker and the Rust line for Home Assistant."""
    P = {p["repo"]: p for p in PROJECTS}
    ts, rs, ha = "#3178c6", P["bshb-rs"]["color"], "#18BCF2"
    width, height = 980, 280
    parts = [
        eco_flow("M210 140 C 250 140, 250 82, 290 82", ts, 2.4, 0),
        eco_flow("M490 82 H 560", ts, 2.4, .4),
        eco_flow("M740 82 H 790", ts, 2.4, .8),
        eco_flow("M210 140 C 250 140, 250 197, 290 197", rs, 1.6, .2),
        eco_flow("M490 197 C 525 197, 525 167, 560 167", rs, 1.6, .5),
        eco_flow("M490 197 C 525 197, 525 227, 560 227", rs, 1.6, .7),
        eco_flow("M740 167 C 765 167, 765 197, 790 197", ha, 1.6, .9),
        eco_flow("M740 227 C 765 227, 765 197, 790 197", ha, 1.6, 1.1),
        eco_node(icons, 30, 117, 180, "Controller", "Bosch SHC · local", ("mdi", "router-wireless"), BOSCH, 0),
        eco_node(icons, 290, 59, 200, "smart-home-bridge", "TypeScript library",
                 ("logos", "typescript-icon"), P["bosch-smart-home-bridge"]["color"], .2),
        eco_node(icons, 560, 59, 180, "ioBroker.bshb", "adapter · npm", P["ioBroker.bshb"]["icon"],
                 P["ioBroker.bshb"]["color"], .4),
        eco_node(icons, 790, 59, 160, "ioBroker", "", ("mdi", "iobroker"), "#3399CC", .6),
        eco_node(icons, 290, 174, 200, "bshb-rs", "Rust library", ("simple-icons", "rust"), rs, .2),
        eco_node(icons, 560, 144, 180, "HA integration", "native · no broker", ("mdi", "puzzle"), ha, .4),
        eco_node(icons, 560, 204, 180, "bshb-mqtt", "MQTT discovery", ("simple-icons", "mqtt"), "#A64CC9", .5),
        eco_node(icons, 790, 174, 160, "Home Assistant", "", ("simple-icons", "homeassistant"), ha, .6),
        f'<text x="390" y="50" text-anchor="middle" class="lane" fill="{ts}">TYPESCRIPT · SINCE 2019</text>',
        f'<text x="390" y="266" text-anchor="middle" class="lane" fill="{rs}">RUST · SINCE 2026</text>',
    ]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Bosch Smart Home: bosch-smart-home-bridge and ioBroker.bshb for ioBroker, bshb-rs for Home Assistant">
<style>.h{{font-family:{SANS};font-weight:700;font-size:13px;letter-spacing:2.5px;fill:@muted@}}
.nl{{font-family:{SANS};font-weight:700;font-size:14px;fill:@fg@}}.ns{{font-family:{SANS};font-size:11.5px;fill:@muted@}}
.lane{{font-family:{SANS};font-size:11px;font-weight:600;letter-spacing:1px}}
.fl{{animation:fl linear infinite}}@keyframes fl{{to{{stroke-dashoffset:-40}}}}
.nd{{animation:in .6s ease-out both}}
@keyframes in{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:none}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect x="1" y="1" width="{width - 2}" height="{height - 2}" rx="16" fill="@card2@" stroke="@tile_stroke@"/>
<text x="{width / 2}" y="24" text-anchor="middle" class="h">BOSCH SMART HOME · ONE CONTROLLER, TWO STACKS</text>
{''.join(parts)}
</svg>"""
    return fill(svg, T)


# ---------------------------------------------------------------- main
def write(path, text):
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    out = pathlib.Path(args[0]) if args else pathlib.Path(__file__).parent
    out.mkdir(parents=True, exist_ok=True)
    icons = fetch_icons(TECH + SMARTHOME + UI_ICONS)
    fetch_projects()

    if "--all-phases" in sys.argv:
        for name in PHASES:
            write(out / f"banner-{name}.svg", banner(name))
    write(out / "banner.svg", banner(phase_now()))
    write(out / "tech.svg", strip("LANGUAGES &amp; TOOLS", TECH, icons))
    write(out / "smarthome.svg", strip("SMART HOME", SMARTHOME, icons))
    for i, p in enumerate(PROJECTS):
        write(out / f"card-{p['repo'].lower()}.svg", card(p, icons, i))
    write(out / "bosch.svg", ecosystem(icons))
    write(out / "shipped.svg", shipped(fetch_releases()))
    print("phase:", phase_now(), "->", sorted(f.name for f in out.glob("*.svg")))


if __name__ == "__main__":
    main()
