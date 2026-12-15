"""Draw the profile README as release notes, in the portfolio's design system.

Usage: python3 release-notes/build.py            (static panels + activity; activity needs GITHUB_TOKEN)
       python3 release-notes/build.py --static   (everything except activity)

Writes release-notes/out/<panel>-light.svg and <panel>-dark.svg, plus README.md at the repo root.
Standard library only, so the daily GitHub Action needs no install step.
"""
import base64
import datetime as dt
import html
import json
import os
import pathlib
import sys
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"
P = json.loads((HERE / "profile.json").read_text())
WIDTHS = json.loads((HERE / "widths.json").read_text())
ICONS = json.loads((HERE / "icons.json").read_text())
ICONS["cursor"] = {"viewBox": "0 0 24 24", "paths": ["M11.503.131 1.891 5.678a.84.84 0 0 0-.42.726v11.188c0 .3.162.575.42.724l9.609 5.55a1 1 0 0 0 .998 0l9.61-5.55a.84.84 0 0 0 .42-.724V6.404a.84.84 0 0 0-.42-.726L12.497.131a1.01 1.01 0 0 0-.996 0M2.657 6.338h18.55c.263 0 .43.287.297.515L12.23 22.918c-.062.107-.229.064-.229-.06V12.335a.59.59 0 0 0-.295-.51l-9.11-5.257c-.109-.063-.064-.23.061-.23"]}
ICONS["claude"] = {"viewBox": "0 0 24 24", "paths": ["M21 10.5h3v3h-3v3h-1.5v3H18v-3h-1.5v3H15v-3H9v3H7.5v-3H6v3H4.5v-3H3v-3H0v-3h3v-6h18Zm-15 0h1.5v-3H6Zm10.5 0H18v-3h-1.5z"]}

# DESIGN.md tokens. Dark is the same roles re-tuned for GitHub's dark canvas, not an inversion.
THEMES = {
    "light": {"paper": "#ffffff", "ink": "#0d1117", "soft": "#4a5260", "line": "#e3e6ea", "wash": "#f3f4f6",
              "tag": "#2346ff", "tag_wash": "#e8edff", "added": "#0a7f3f", "added_wash": "#e3f6ea"},
    "dark": {"paper": "#0d1117", "ink": "#f0f6fc", "soft": "#9aa3ae", "line": "#30363d", "wash": "#161b22",
             "tag": "#7d93ff", "tag_wash": "#1a2352", "added": "#3fb950", "added_wash": "#10301c"},
}
W = 1000  # every panel shares one width, so they stack into one column
MONO_FONTS = {400: "jb-400", 700: "jb-700"}


def esc(s):
    return html.escape(str(s), quote=True)


def measure(text, size, weight=400, mono=False, track=0.0):
    table = WIDTHS[(MONO_FONTS if mono else {}).get(weight, f"sg-{weight}")]
    return sum(table.get(c, .55) for c in text) * size + track * size * max(len(text) - 1, 0)


def wrap(runs, size, width, weight_of):
    """Greedy word wrap over styled runs [(text, style)] -> lines of [(text, style, x)]."""
    lines, line, x = [], [], 0.0
    for text, style in runs:
        wt = weight_of(style)
        for i, word in enumerate(text.split(" ")):
            piece = ("" if i == 0 else " ") + word
            w = measure(piece, size, wt)
            if x + w > width and line:
                lines.append(line)
                piece, line, x = word, [], 0.0
                w = measure(piece, size, wt)
            if piece:
                line.append((piece, style, x))
                x += w
    return lines + [line] if line else lines


class Svg:
    """One panel: collects body markup and the font weights it uses, embeds only those."""

    def __init__(self, theme, height, label, width=W):
        self.t, self.h, self.w, self.label, self.body, self.sans, self.mono = THEMES[theme], height, width, label, [], set(), set()
        self.url = None

    def text(self, x, y, s, size, weight=400, fill="ink", mono=False, track=0.0, anchor="start", extra=""):
        (self.mono if mono else self.sans).add(weight)
        lead = len(s) - len(s.lstrip(" "))  # SVG drops leading spaces, so turn them into x offset
        if lead and anchor == "start":
            x, s = x + measure(" " * lead, size, weight, mono), s[lead:]
        fam = "JB" if mono else "SG"
        ls = f' letter-spacing="{track}em"' if track else ""
        an = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.body.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" font-weight="{weight}" '
                         f'fill="{self.t.get(fill, fill)}"{ls}{an}{extra}>{esc(s)}</text>')

    def raw(self, s):
        self.body.append(s)

    def rule(self, y):
        self.raw(f'<rect x="0" y="{y}" width="{W}" height="1" fill="{self.t["line"]}"/>')

    def heading(self, y, title, subtitle):
        """Section title (800, tight) with its Soft Graphite one-line subtitle."""
        self.text(0, y, title, 44, 800, track=-.03)
        self.text(0, y + 40, subtitle, 18, 400, "soft")

    def render(self):
        faces = "".join(f"@font-face{{font-family:SG;font-weight:{w};src:url(data:font/woff2;base64,{font(f'sg-{w}')}) format('woff2')}}" for w in sorted(self.sans))
        faces += "".join(f"@font-face{{font-family:JB;font-weight:{w};src:url(data:font/woff2;base64,{font(MONO_FONTS[w])}) format('woff2')}}" for w in sorted(self.mono))
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-label="{esc(self.label)}">'
                f'<style>{faces}</style><rect width="{self.w}" height="{self.h}" fill="{self.t["paper"]}"/>{"".join(self.body)}</svg>')


_fonts = {}


def font(name):
    if name not in _fonts:
        _fonts[name] = base64.b64encode((HERE / "fonts" / f"{name}.woff2").read_bytes()).decode()
    return _fonts[name]


def version(start):
    month, year = start.split()
    q = (["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"].index(month[:3].lower())) // 3 + 1
    return f"v{year}.Q{q}"


def icon(key, x, y, size, color):
    if key.endswith(".png"):
        data = base64.b64encode((HERE / key).read_bytes()).decode()
        return f'<image x="{x}" y="{y}" width="{size}" height="{size}" href="data:image/png;base64,{data}"/>'
    ic = ICONS[key]
    vb = float(ic["viewBox"].split()[2])
    return (f'<g transform="translate({x} {y}) scale({size / vb})" fill="{color}">'
            + "".join(f'<path d="{d}"/>' for d in ic["paths"]) + "</g>")


def plus(s, x, y):
    """Changelog marker: a 20x22 Added Wash square with a bold mono Added Green plus."""
    s.raw(f'<rect x="{x}" y="{y}" width="20" height="22" fill="{s.t["added_wash"]}"/>')
    s.text(x + 10, y + 16, "+", 14, 700, "added", mono=True, anchor="middle")


def badge(s, x, y, label, size=13):
    """Green-on-wash chip (Latest release / Published). Square, never rounded."""
    w = measure(label, size, 600) + 20
    s.raw(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="{size + 13}" fill="{s.t["added_wash"]}"/>')
    s.text(x + 10, y + size + 4, label, size, 600, "added")
    return w


# ---------------------------------------------------------------- panels

def hero(theme, d=None):
    cur = P["experiences"][0]
    v = version(cur["start"])
    label = f'{v}. {P["greeting"]} {cur["role"]} @ {cur["company"]}. Latest release.'
    if d:
        label += (f' Last 12 months: {d["total"]:,} contributions, {d["prs"]} pull requests ({d["merged"]} merged,'
                  f' {d["open"]} open for review), {d["active"]} active days.')
    s = Svg(theme, 560, label)
    t = s.t
    # The one authored moment, from the portfolio's install loader: the tagline swaps and a 3px bar fills once.
    s.raw(f'<rect x="0" y="40" width="300" height="1" fill="{t["line"]}"/>'
          f'<rect x="0" y="39" width="300" height="3" fill="{t["tag"]}"><animate attributeName="width" values="0;300" dur="1s" calcMode="spline" keySplines=".16 1 .3 1" fill="freeze"/></rect>')
    s.text(0, 24, f"installing himanshu@{v}", 14, 400, "soft", mono=True,
           extra='><animate attributeName="opacity" values="1;1;0" keyTimes="0;.99;1" dur="1.1s" fill="freeze"/')
    s.text(0, 24, f"installed himanshu@{v}", 14, 400, "soft", mono=True,
           extra=' opacity="1"><animate attributeName="opacity" values="0;0;1" keyTimes="0;.99;1" dur="1.1s"/')
    # Version: Black, display size, Release Tag Blue; each glyph rises 16px, staggered 40ms, visible by default.
    size, track, x = 112, -.04, 0.0
    for i, ch in enumerate(v):
        lag = .04 * i
        s.text(x, 150, ch, size, 900, "tag",
               extra=f'><animateTransform attributeName="transform" type="translate" values="0 16;0 16;0 0" keyTimes="0;{lag / (lag + .5):.3f};1" dur="{lag + .5:.2f}s" calcMode="spline" keySplines="0 0 1 1;.16 1 .3 1"/>'
                     f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{lag / (lag + .5):.3f};1" dur="{lag + .5:.2f}s"/')
        x += measure(ch, size, 900) + track * size + (.06 * size if ch == "v" else 0)
    s.text(0, 222, P["greeting"], 52, 900, track=-.035)
    # Muted second half: role in Medium Soft Graphite, then the Latest release chip where the line ends.
    role_lines = wrap([(cur["role"], "soft"), (f' @ {cur["company"]}', "soft")], 32, 590, lambda _: 500)
    y = 266
    for ln in role_lines:
        s.text(0, y, "".join(p for p, _, _ in ln), 32, 500, "soft", track=-.03)
        y += 38
    bx = measure("".join(p for p, _, _ in role_lines[-1]), 32, 500, track=-.03) + 14
    if bx + measure("Latest release", 13, 600) + 20 <= 600:
        badge(s, bx, y - 38 - 22, "Latest release")
    else:
        badge(s, 0, y - 20, "Latest release")
        y += 30
    # Lead: Soft Graphite, key phrase in Semibold Ink, capped near 40ch.
    y += 34
    for ln in wrap([(a, b) for a, b in P["bio"]], 21, 520, lambda st: 600 if st == "strong" else 400):
        for piece, st, px in ln:
            s.text(px, y, piece, 21, 600 if st == "strong" else 400, "ink" if st == "strong" else "soft")
        y += 31
    if d:
        stats_card(s, d, 640, 360)
    return s


def countup(s, x, y, value, size, delay, fmt="{:,}", frames=14, dur=1.1):
    """Right-aligned number that counts up once; the final value is the visible default."""
    total = delay + dur
    for j in range(1, frames + 1):
        v = round(value * (1 - (1 - j / frames) ** 3))  # ease-out cubic
        a, b = (delay + dur * (j - 1) / frames) / total, (delay + dur * j / frames) / total
        if j < frames:
            anim = f' opacity="0"><animate attributeName="opacity" values="0;1;0" keyTimes="0;{a:.3f};{b:.3f}" calcMode="discrete" dur="{total:.2f}s"/'
        else:
            anim = f'><animate attributeName="opacity" values="0;1" keyTimes="0;{a:.3f}" calcMode="discrete" dur="{total:.2f}s"/'
        s.text(x, y, fmt.format(v), size, 800, track=-.02, anchor="end", extra=anim)


def stats_card(s, d, px, pw):
    """Hero stats: monthly contributions as square bars that grow once, then a key/value list that counts up."""
    t = s.t
    s.raw(f'<rect x="{px + .5}" y=".5" width="{pw - 1}" height="559" fill="none" stroke="{t["line"]}"/>')
    # Stock-style: the "price" is the rolling 30-day contribution count, one point per day, with daily volume below.
    counts = [x["contributionCount"] for x in d["days"]]
    roll = [sum(counts[max(0, i - 29):i + 1]) for i in range(len(counts))]
    now, before = roll[-1], roll[-31] if len(roll) > 30 else roll[0]
    delta = now - before
    pct = f" ({delta / before * 100:+.0f}%)" if before else ""
    # Instrument header: the site's { H } mark as the ticker logo, the name as the instrument.
    s.raw(icon("logo.png", px + 20, 18, 36, ""))
    s.text(px + 66, 33, P["name"], 15, 800, track=-.01)
    s.text(px + 66, 51, "HK2025 · contributions, rolling 30d", 11, 400, "soft", mono=True)
    s.text(px + 20, 100, f"{now:,}", 34, 800, track=-.02)
    up = delta >= 0
    chip = f"{'▲' if up else '▼'} {abs(delta):,}{pct} 30d"
    cwid = measure(chip, 12, 700, mono=True) + 16
    vx = px + 20 + measure(f"{now:,}", 34, 800, track=-.02) + 12
    s.raw(f'<rect x="{vx:.1f}" y="78" width="{cwid:.1f}" height="24" fill="{t["added_wash"] if up else t["wash"]}"/>')
    s.text(vx + 8, 94, chip, 12, 700, "added" if up else "soft", mono=True)

    cx, cw, top, base = px + 20, pw - 40, 128, 214
    hi = max(roll) or 1
    n = len(roll)
    X = lambda i: cx + cw * i / (n - 1)
    Y = lambda v: base - (base - top) * v / hi
    path = "M" + " L".join(f"{X(i):.1f} {Y(v):.1f}" for i, v in enumerate(roll))
    length = sum(((X(i + 1) - X(i)) ** 2 + (Y(roll[i + 1]) - Y(roll[i])) ** 2) ** .5 for i in range(n - 1))
    ease = 'calcMode="spline" keySplines=".16 1 .3 1"'
    # Gridlines with mono price labels on the right, like a trading chart.
    for frac in (0, .5, 1):
        gy = Y(hi * frac)
        s.raw(f'<rect x="{cx}" y="{gy:.1f}" width="{cw}" height="1" fill="{t["line"]}"/>')
        s.text(cx + cw, gy - 4, f"{round(hi * frac):,}", 10, 400, "soft", mono=True, anchor="end")
    s.raw(f'<path d="{path} L{cx + cw:.1f} {base} L{cx} {base} Z" fill="{t["added_wash"]}"><animate attributeName="opacity" values="0;0;1" keyTimes="0;.6;1" dur="1.6s"/></path>'
          f'<path d="{path}" fill="none" stroke="{t["added"]}" stroke-width="1.6" stroke-linejoin="round" stroke-dasharray="{length:.1f}">'
          f'<animate attributeName="stroke-dashoffset" values="{length:.1f};0" dur="1.4s" begin=".2s" fill="freeze" {ease}/></path>')
    # Daily volume: thin bars, the heaviest day in Ink.
    vtop, vbase, peak = 222, 252, max(counts) or 1
    bw = cw / n
    s.raw("".join(f'<rect x="{cx + i * bw:.2f}" y="{vbase - (vbase - vtop) * c / peak:.1f}" width="{max(bw - .3, .6):.2f}" height="{(vbase - vtop) * c / peak:.1f}" fill="{t["ink"] if c == peak else t["soft"]}" opacity="{1 if c == peak else .45}"/>'
                  for i, c in enumerate(counts) if c))
    s.raw(f'<rect x="{cx}" y="{vbase}" width="{cw}" height="1" fill="{t["line"]}"/>')
    seen = set()
    for i, x in enumerate(d["days"]):
        m = x["date"][:7]
        if x["date"].endswith("-01") and m not in seen and 6 < i < n - 6:
            seen.add(m)
            s.text(X(i), vbase + 18, dt.date.fromisoformat(x["date"]).strftime("%b")[0], 10, 400, "soft", mono=True, anchor="middle")
    ex, ey = X(n - 1), Y(now)
    s.raw(f'<rect x="{ex - 5:.1f}" y="{ey - 5:.1f}" width="10" height="10" fill="{t["tag"]}">'
          f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;.9;1" dur="1.6s"/></rect>')
    s.raw(f'<rect x="{px}" y="296" width="{pw}" height="1" fill="{t["line"]}"/>')
    rows = [("Contributions", d["total"]), ("Pull requests", d["prs"]), ("Merged", d["merged"]),
            ("Open for review", d["open"]), ("Active days", d["active"])]
    for i, (k, v) in enumerate(rows):
        y = 336 + i * 44
        if i:
            s.raw(f'<rect x="{px + 20}" y="{y - 28}" width="{pw - 40}" height="1" fill="{t["line"]}"/>')
        s.text(px + 20, y, k, 15, 400, "soft")
        countup(s, px + pw - 20, y + 2, v, 24, .4 + i * .12)


def releases(theme):
    s = Svg(theme, 120, "Releases: " + ", ".join(f'{version(e["start"])} {e["short"]}' for e in P["experiences"]))
    t, n = s.t, len(P["experiences"])
    col = W / n
    for i, e in enumerate(P["experiences"]):
        x, cur = i * col, i == 0
        s.raw(f'<rect x="{x:.1f}" y="45.5" width="{col:.1f}" height="1" fill="{t["line"]}"/>'
              f'<rect x="{x + 1:.1f}" y="41" width="10" height="10" fill="{t["tag"] if cur else t["paper"]}" stroke="{t["tag"] if cur else t["ink"]}" stroke-width="2"/>')
        s.text(x, 84, version(e["start"]), 18, 800, "tag" if cur else "ink", track=-.02)
        s.text(x, 106, e["short"], 14, 400, "soft")
    s.rule(0)
    s.rule(119)
    return s


def dependencies(theme):
    deps, cols, ch = P["dependencies"], 6, 54
    rows = -(-len(deps) // cols)
    top = 112
    s = Svg(theme, top + rows * ch + 1, "Dependencies: " + ", ".join(d[0] for d in deps))
    t = s.t
    s.heading(46, "Dependencies", "Tech I work with")
    cw = W / cols
    for i, (name, key, color) in enumerate(deps):
        x, y = (i % cols) * cw, top + (i // cols) * ch
        s.raw(icon(key, x + 16, y + 16, 22, t.get(color, color)))
        s.text(x + 48, y + 33, name, 15, 500)
    for r in range(rows + 1):  # continuous hairline lattice
        s.raw(f'<rect x="0" y="{top + r * ch}" width="{W}" height="1" fill="{t["line"]}"/>')
    for c in range(cols + 1):
        s.raw(f'<rect x="{min(c * cw, W - 1):.1f}" y="{top}" width="1" height="{rows * ch}" fill="{t["line"]}"/>')
    return s


def projects_head(theme):
    s = Svg(theme, 92, f'Projects. {P["projects_intro"]}')
    s.heading(46, "Projects", P["projects_intro"])
    return s


def project(theme, pr):
    tech = pr["tech"]
    desc = wrap([(pr["description"], "soft")], 16, 560, lambda _: 400)
    url = pr.get("live") or pr.get("source")
    tech_rows, tx = 1, 400
    for name in tech:
        w = measure(name, 14, 400)
        if tx + w > W - 22:
            tech_rows, tx = tech_rows + 1, 400
        tx += w + 18
    h = max(150, 50 + len(desc) * 25 + (tech_rows - 1) * 22 + (18 + 36 if pr.get("live") else 0) + 24)
    s = Svg(theme, h, f'{pr["title"]}: {pr["subtitle"]}. {pr["description"]}')
    t = s.t
    # Package card: square, Paper, 1.5px Ink stroke because it opens somewhere.
    s.raw(f'<rect x=".75" y=".75" width="{W - 1.5}" height="{h - 1.5}" fill="{t["paper"]}" stroke="{t["ink"]}" stroke-width="1.5"/>')
    s.text(22, 54, pr["title"], 34, 900, track=-.03)
    s.text(22, 86, pr["subtitle"], 17, 500)
    if pr.get("live"):
        badge(s, 22, 104, "Published", 12)
    x0, y = 400, 40
    for ln in desc:
        s.text(x0, y, "".join(p for p, _, _ in ln), 16, 400, "soft")
        y += 25
    y += 10
    tx = x0
    for name in tech:  # list items sit apart by gap, never joined with middle dots
        w = measure(name, 14, 400)
        if tx + w > W - 22:
            tx, y = x0, y + 22
        s.text(tx, y, name, 14, 400, "soft")
        tx += w + 18
    if pr.get("live"):
        cmd = f'open {pr["live"]}'
        y += 18
        lw = measure(cmd + (f' --password {pr["password"]}' if pr.get("password") else ""), 14, 400, mono=True) + 24
        s.raw(f'<rect x="{x0}" y="{y}" width="{lw:.1f}" height="36" fill="{t["wash"]}"/>')
        s.text(x0 + 12, y + 23, cmd, 14, 400, mono=True)
        if pr.get("password"):
            s.text(x0 + 12 + measure(cmd + " ", 14, 400, mono=True), y + 23, f'--password {pr["password"]}', 14, 400, "soft", mono=True)
    s.url = url
    return s


def button(theme, label, kind, icon_key=None, icon_color=None):
    """48px blunt block. primary = Ink fill; ghost = Paper with a 1.5px Ink stroke."""
    tw = measure(label, 15, 600)
    w = round(tw + 40 + (26 if icon_key else 0))
    s = Svg(theme, 48, label, w)
    t = s.t
    primary = kind == "primary"
    s.raw(f'<rect x=".75" y=".75" width="{w - 1.5}" height="46.5" fill="{t["ink"] if primary else t["paper"]}" stroke="{t["ink"]}" stroke-width="1.5"/>')
    x = 20
    if icon_key:
        s.raw(icon(icon_key, x, 15, 18, t.get(icon_color, icon_color)))
        x += 26
    s.text(x, 29.5, label, 15, 600, "paper" if primary else "ink")
    return s


# ---------------------------------------------------------------- activity (live data)

QUERY = """query($login:String!){user(login:$login){
  contributionsCollection{totalCommitContributions totalPullRequestContributions
    contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}
    commitContributionsByRepository(maxRepositories:10){repository{name isPrivate} contributions{totalCount}}}
  repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){totalCount
    nodes{languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""


def fetch(token):
    req = urllib.request.Request("https://api.github.com/graphql", json.dumps({"query": QUERY, "variables": {"login": P["login"]}}).encode(),
                                 {"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "release-notes"})
    data = json.load(urllib.request.urlopen(req, timeout=60))
    if "errors" in data:
        raise SystemExit(f"GitHub API error: {data['errors'][0]['message']}")
    u = data["data"]["user"]
    cc = u["contributionsCollection"]
    days = [d for w in cc["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    best = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        best = max(best, run)
    cur = 0
    for d in reversed(days):
        if d["contributionCount"]:
            cur += 1
        elif d is not days[-1]:  # today without contributions yet does not break the streak
            break
    langs = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    total = sum(langs.values()) or 1
    # The GraphQL PR count skips private repos (they fold into an anonymous restricted count), so count PRs
    # with search, which sees every repo the token can read. Only totals are used, never repo names.
    since = days[0]["date"]
    def prs(extra=""):
        q = urllib.parse.quote(f'author:{P["login"]} type:pr created:>={since} {extra}'.strip())
        r = urllib.request.Request(f"https://api.github.com/search/issues?q={q}&per_page=1",
                                   headers={"Authorization": f"bearer {token}", "User-Agent": "release-notes"})
        return json.load(urllib.request.urlopen(r, timeout=60))["total_count"]
    # Never name private repositories: the local token can see them, the README is public.
    repos = [(r["repository"]["name"], r["contributions"]["totalCount"]) for r in cc["commitContributionsByRepository"] if not r["repository"]["isPrivate"]]
    return {"total": cc["contributionCalendar"]["totalContributions"], "days": days, "active": sum(1 for d in days if d["contributionCount"]),
            "prs": prs(), "merged": prs("is:merged"), "open": prs("is:open"), "best": best, "current": cur,
            "repos": repos[:3], "public": u["repositories"]["totalCount"],
            "langs": [(n, s / total * 100) for n, s in sorted(langs.items(), key=lambda kv: -kv[1])[:4]]}


def figure_runs(parts):
    """Strings wrapped in [] become figures: Release Tag Blue Semibold on Tag Wash."""
    runs = []
    for i, part in enumerate(parts.split("[")):
        if i == 0:
            runs.append((part, "ink"))
            continue
        fig, rest = part.split("]", 1)
        runs += [(fig, "fig"), (rest, "ink")]
    return [r for r in runs if r[0]]


def activity(theme, d):
    first, last = d["days"][0]["date"], d["days"][-1]["date"]
    fmt = lambda iso: dt.date.fromisoformat(iso).strftime("%b %Y")
    bullets = [  # totals live in the hero stats card; these are the details behind them
        f'Longest streak of [{d["best"]}] days; current streak [{d["current"]}] ' + ("day" if d["current"] == 1 else "days"),
    ]
    if d["repos"]:
        named = [f'{name} [{c}]' for name, c in d["repos"]]
        bullets.append("Most commits to " + (", ".join(named[:-1]) + " and " + named[-1] if len(named) > 1 else named[0]))
    if d["langs"]:
        bullets.append("Languages by code size: " + ", ".join(f'{name} [{p:.0f}%]' for name, p in d["langs"]))
    x0, rw = 200, W - 200
    lines = [wrap(figure_runs(b), 17, rw - 34, lambda st: 600 if st == "fig" else 400) for b in bullets]
    body_h = sum(len(l) * 28 + 16 for l in lines)
    grid_y = 112 + 30 + body_h + 34
    cell, gap = 12, 3
    weeks = -(-len(d["days"]) // 7)
    h = grid_y + 7 * (cell + gap) + 56
    s = Svg(theme, h, f'Activity, {fmt(first)} to {fmt(last)}: ' + "; ".join(b.replace("[", "").replace("]", "") for b in bullets))
    t = s.t
    s.heading(46, "Activity", "The last 12 months on GitHub, redrawn every morning")
    # Changelog row: left column is the period, right column the + bullets.
    s.text(0, 142 + 6, "12 months", 22, 800, "tag", track=-.02)
    s.text(0, 170 + 6, f"{fmt(first)} - {fmt(last)}", 14, 400, "soft", mono=True)
    y = 142
    for ln_set in lines:
        plus(s, x0, y - 16)
        for ln in ln_set:
            for piece, st, px in ln:
                if st == "fig":
                    lead = len(piece) - len(piece.lstrip(" "))
                    fx = x0 + 34 + px + measure(" " * lead, 17, 600)
                    s.raw(f'<rect x="{fx - 3:.1f}" y="{y - 17}" width="{measure(piece.strip(), 17, 600) + 6:.1f}" height="23" fill="{t["tag_wash"]}"/>')
                s.text(x0 + 34 + px, y, piece, 17, 600 if st == "fig" else 400, "tag" if st == "fig" else "ink")
            y += 28
        y += 16
    # Contribution lattice: square cells; shipped days in Added Green, empty days in Wash.
    s.rule(y - 8)
    hexes = [t["added_wash"], t["added"]]
    mix = lambda a, b, k: "#" + "".join(f"{round(int(a[i:i + 2], 16) + (int(b[i:i + 2], 16) - int(a[i:i + 2], 16)) * k):02x}" for i in (1, 3, 5))
    peak = max((x["contributionCount"] for x in d["days"]), default=1) or 1
    off = (dt.date.fromisoformat(first).weekday() + 1) % 7
    gx = x0
    cells = []
    month_seen = None
    for i, day in enumerate(d["days"]):
        k, r = divmod(i + off, 7)
        c = day["contributionCount"]
        if c == 0:
            fill = t["wash"]
        else:  # quartiles on a log-ish scale so one huge day doesn't flatten the rest
            q = min(3, int((c / peak) ** .5 * 4))
            fill = mix(hexes[0], hexes[1], (.35, .55, .8, 1)[q])
        cells.append(f'<rect x="{gx + k * (cell + gap)}" y="{grid_y + r * (cell + gap)}" width="{cell}" height="{cell}" fill="{fill}"><title>{day["date"]}: {c}</title></rect>')
        m = day["date"][:7]
        if r == 0 and m != month_seen and k < weeks - 1:
            month_seen = m
            s.text(gx + k * (cell + gap), grid_y - 10, dt.date.fromisoformat(day["date"]).strftime("%b"), 12, 400, "soft", mono=True)
    s.raw("".join(cells))
    s.text(0, grid_y + 11, "Contributions", 15, 500)
    s.text(0, grid_y + 33, "one square per day", 14, 400, "soft")
    ly = grid_y + 7 * (cell + gap) + 22
    lx = W - 5 * (cell + 4) - measure("More", 12, 400, mono=True)
    s.text(lx - 10, ly + 10, "Less", 12, 400, "soft", mono=True, anchor="end")
    for j, f in enumerate([t["wash"]] + [mix(hexes[0], hexes[1], k) for k in (.35, .55, .8, 1)]):
        s.raw(f'<rect x="{lx + j * (cell + 4):.1f}" y="{ly}" width="{cell}" height="{cell}" fill="{f}"/>')
    s.text(W, ly + 10, "More", 12, 400, "soft", mono=True, anchor="end")
    s.text(x0, ly + 10, f"updated {dt.date.today():%d %b %Y}", 12, 400, "soft", mono=True)
    return s


# ---------------------------------------------------------------- README

def pic(name, alt, width="100%", href=None):
    img = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="release-notes/out/{name}-dark.svg">'
           f'<img src="release-notes/out/{name}-light.svg" width="{width}" alt="{esc(alt)}"></picture>')
    return f'<a href="{esc(href)}">{img}</a>' if href else img


def main():
    OUT.mkdir(exist_ok=True)
    panels = {}
    has_activity = "--static" not in sys.argv
    data = None
    if has_activity:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            raise SystemExit("Activity needs GITHUB_TOKEN (or run with --static).")
        data = fetch(token)
    for theme in THEMES:
        def save(name, svg):
            (OUT / f"{name}-{theme}.svg").write_text(svg.render())
            panels[name] = svg
        save("hero", hero(theme, data))
        if data:
            save("activity", activity(theme, data))
        save("releases", releases(theme))
        save("dependencies", dependencies(theme))
        save("projects", projects_head(theme))
        for i, pr in enumerate(P["projects"]):
            save(f"project-{i + 1}", project(theme, pr))
        save("btn-portfolio", button(theme, "Portfolio", "primary"))
        save("btn-linkedin", button(theme, "LinkedIn", "ghost", "SiLinkedin", "#0A66C2"))
        save("btn-resume", button(theme, "Resume", "ghost"))

    L = P["links"]
    md = [
        f'<p>{pic("hero", panels["hero"].label)}</p>',
        "<p>" + "&nbsp;".join(pic(b, panels[b].label, panels[b].w, L[b[4:]]) for b in ("btn-portfolio", "btn-linkedin", "btn-resume")) + "</p>",
        f'<p>{pic("releases", panels["releases"].label, href=L["portfolio"] + "/#experience")}</p>',
    ]
    if (OUT / "activity-light.svg").exists():
        md.append(f'<p>{pic("activity", panels["activity"].label if has_activity else "Activity over the last 12 months")}</p>')
    md.append(f'<p>{pic("dependencies", panels["dependencies"].label)}</p>')
    md.append(f'<p>{pic("projects", panels["projects"].label)}</p>')
    for i, pr in enumerate(P["projects"]):
        md.append(f'<p>{pic(f"project-{i + 1}", panels[f"project-{i + 1}"].label, href=panels[f"project-{i + 1}"].url)}</p>')
    (HERE.parent / "README.md").write_text("\n\n".join(md) + "\n")
    print(f"wrote {len(list(OUT.glob('*.svg')))} panels and README.md")


def check():
    assert version("Sep 2026") == "v2026.Q3" and version("Jan 2026") == "v2026.Q1" and version("Dec 2024") == "v2024.Q4"
    assert figure_runs("[1,583] contributions across [141] days") == [("1,583", "fig"), (" contributions across ", "ink"), ("141", "fig"), (" days", "ink")]
    lines = wrap([("aaa bbb ccc", "x")], 10, measure("aaa bbb", 10) + 1, lambda _: 400)
    assert ["".join(p for p, _, _ in ln) for ln in lines] == ["aaa bbb", "ccc"], lines
    print("ok")


if __name__ == "__main__":
    check() if "--check" in sys.argv else main()
