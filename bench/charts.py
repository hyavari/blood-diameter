#!/usr/bin/env python3
"""Draw the decode and encode results as SVG charts (docs/decode.svg, docs/encode.svg).

  python3 bench/charts.py [results-dir]
  python3 bench/charts.py --site <dir> [results-dir]    charts in the style of a Hugo site (no background, text in the page colour)

Bars show nanoseconds per message on a log scale; a shorter bar is faster. The SVGs follow the
reader's light or dark setting.
"""
import json
import math
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
site_dir = None
if args[:1] == ["--site"]:
    site_dir = args[1]
    args = args[2:]
res = args[0] if args else os.path.join(here, "results")
out_dir = site_dir or os.path.join(os.path.dirname(here), "docs")

SETS = [("cer", "CER"), ("dwr", "DWR"), ("ulr", "S6a ULR"), ("ula", "S6a ULA (3 APNs)"),
        ("ula_big", "S6a ULA (30 APNs)"), ("ccr", "Gx CCR"), ("unknown64k", "64 KB of unknown AVPs")]


def load(name):
    out = {}
    path = os.path.join(res, name)
    if not os.path.exists(path):
        return out
    for line in open(path):
        if line.strip():
            d = json.loads(line)
            if "medianNsPerMsg" in d:
                out[(d["impl"], os.path.basename(d["file"]).replace(".bin", ""))] = d["medianNsPerMsg"]
    return out


def human(ns):
    if ns >= 1e6:
        return f"{ns / 1e6:.1f} ms"
    if ns >= 1e3:
        return f"{ns / 1e3:.1f} µs"
    return f"{ns:.0f} ns"


STYLE = """
  .bg{fill:#ffffff} .fg{fill:#1f2328} .mut{fill:#59636e} .grid{stroke:#d1d9e0}
  .node{fill:#8a8f98} .go{fill:#3b82c4} .blood{fill:#c8102e}
  @media (prefers-color-scheme: dark){
    .bg{fill:#0d1117} .fg{fill:#e6edf3} .mut{fill:#9198a1} .grid{stroke:#30363d}
    .node{fill:#8b949e} .go{fill:#58a6ff} .blood{fill:#ff5266}
  }
  text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}
"""


SITE_COLORS = {"node": "#8b949e", "go": "#3b82f6", "blood": "#e11d48"}


def site_chart(title, subtitle, series, rows, fname):
    """Same chart in the style of the Hugo site: no background, text and grid in the page colour."""
    left, right, top = 160, 80, 86
    bar_h, gap, group_gap = 14, 3, 16
    width = 760
    plot_w = width - left - right
    values = [v for _, _, d in series for v in d.values()]
    lo = 10 ** math.floor(math.log10(min(values)))
    hi = max(values) * 3.5
    span = math.log10(hi) - math.log10(lo)

    def x(v):
        return left + plot_w * (math.log10(v) - math.log10(lo)) / span

    group_h = len(series) * (bar_h + gap) - gap
    height = top + len(rows) * (group_h + group_gap) + 52

    def text(tx, ty, size, body, anchor="start", weight="normal", opacity="1"):
        return (f'<text x="{tx:.1f}" y="{ty:.1f}" font-size="{size}" text-anchor="{anchor}" font-weight="{weight}" '
                f'opacity="{opacity}" font-family="inherit" fill="currentColor">{body}</text>')

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{title}" '
         f'style="width:100%;height:auto;max-width:{width}px;display:block;margin:1.5rem auto"><title>{title}</title>',
         text(24, 30, 17, title, weight="600"), text(24, 52, 13, subtitle, opacity="0.7")]
    lx = left
    for label, cls, _ in series:
        o.append(f'<rect x="{lx}" y="64" width="12" height="12" rx="2" fill="{SITE_COLORS[cls]}"/>')
        o.append(text(lx + 18, 74, 13, label))
        lx += 18 + 7 * len(label) + 24
    e = int(math.log10(lo))
    while 10 ** e <= hi:
        gx = x(10 ** e)
        o.append(f'<line x1="{gx:.1f}" y1="{top - 6}" x2="{gx:.1f}" y2="{height - 40}" stroke="currentColor" stroke-opacity="0.15"/>')
        o.append(text(gx, height - 24, 12, human(10 ** e), anchor="middle", opacity="0.7"))
        e += 1
    o.append(text(left + plot_w / 2, height - 6, 12, "time per message, log scale (shorter is faster)", anchor="middle", opacity="0.7"))
    y = top
    for key, label in rows:
        o.append(text(left - 12, y + group_h / 2 + 4, 13, label, anchor="end"))
        for i, (slabel, cls, d) in enumerate(series):
            v = d.get(key)
            by = y + i * (bar_h + gap)
            if v is None:
                o.append(text(left + 6, by + bar_h - 3, 11, "cannot encode", opacity="0.7"))
                continue
            w = max(x(v) - left, 2)
            o.append(f'<rect x="{left}" y="{by}" width="{w:.1f}" height="{bar_h}" rx="2" fill="{SITE_COLORS[cls]}"/>')
            o.append(text(left + w + 6, by + bar_h - 3, 11, human(v)))
        y += group_h + group_gap
    o.append("</svg>")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, fname), "w").write("".join(o) + "\n")


def chart(title, subtitle, series, rows, fname):
    """series: [(label, css class, {set: ns})]; rows: [(set key, label)]"""
    if site_dir:
        return site_chart(title, subtitle, series, rows, fname)
    left, right, top = 190, 90, 86
    bar_h, gap, group_gap = 15, 3, 16
    width = 900
    plot_w = width - left - right
    values = [v for _, _, d in series for v in d.values()]
    lo = 10 ** math.floor(math.log10(min(values)))
    hi = max(values) * 3.5   # room for the value label after the longest bar
    span = math.log10(hi) - math.log10(lo)

    def x(v):
        return left + plot_w * (math.log10(v) - math.log10(lo)) / span

    group_h = len(series) * (bar_h + gap) - gap
    height = top + len(rows) * (group_h + group_gap) + 56
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="t d">',
         f"<title id=\"t\">{title}</title><desc id=\"d\">{subtitle}</desc>", f"<style>{STYLE}</style>",
         f'<rect class="bg" width="{width}" height="{height}"/>',
         f'<text class="fg" x="24" y="34" font-size="20" font-weight="600">{title}</text>',
         f'<text class="mut" x="24" y="56" font-size="13">{subtitle}</text>']
    # legend
    lx = left
    for label, cls, _ in series:
        o.append(f'<rect class="{cls}" x="{lx}" y="64" width="12" height="12" rx="2"/>')
        o.append(f'<text class="fg" x="{lx + 18}" y="75" font-size="12">{label}</text>')
        lx += 18 + 8 * len(label) + 22
    # grid
    e = int(math.log10(lo))
    while 10 ** e <= hi:
        gx = x(10 ** e)
        o.append(f'<line class="grid" x1="{gx:.1f}" y1="{top - 6}" x2="{gx:.1f}" y2="{height - 44}" stroke-width="1"/>')
        o.append(f'<text class="mut" x="{gx:.1f}" y="{height - 26}" font-size="11" text-anchor="middle">{human(10 ** e)}</text>')
        e += 1
    o.append(f'<text class="mut" x="{left + plot_w / 2:.0f}" y="{height - 8}" font-size="11" text-anchor="middle">time per message, log scale (shorter is faster)</text>')
    y = top
    for key, label in rows:
        o.append(f'<text class="fg" x="{left - 12}" y="{y + group_h / 2 + 4:.1f}" font-size="13" text-anchor="end">{label}</text>')
        for i, (slabel, cls, d) in enumerate(series):
            v = d.get(key)
            by = y + i * (bar_h + gap)
            if v is None:
                o.append(f'<text class="mut" x="{left + 6}" y="{by + bar_h - 3}" font-size="11">cannot encode</text>')
                continue
            w = max(x(v) - left, 2)
            o.append(f'<rect class="{cls}" x="{left}" y="{by}" width="{w:.1f}" height="{bar_h}" rx="2"/>')
            o.append(f'<text class="fg" x="{left + w + 6:.1f}" y="{by + bar_h - 3}" font-size="11">{human(v)}</text>')
        y += group_h + group_gap
    o.append("</svg>")
    os.makedirs(out_dir, exist_ok=True)
    open(os.path.join(out_dir, fname), "w").write("\n".join(o) + "\n")


def pick(d, impl):
    return {k: v for (i, k), v in d.items() if i == impl}


node, go, blood, copy_ = load("node.jsonl"), load("go.jsonl"), load("blood.jsonl"), load("blood-copy.jsonl")
chart("Decode: time per message",
      "Node diameter 0.10.2, go-diameter 4.6.0 and blood-diameter, Apple M2, one thread",
      [("Node", "node", pick(node, "node-diameter-0.10.2")), ("Go", "go", pick(go, "go-diameter-4.6.0")),
       ("Blood, copying values out", "blood", pick(copy_, "blood-diameter+copy"))],
      SETS, "decode.svg")
enode, ego, eblood = load("node-encode.jsonl"), load("go-encode.jsonl"), load("blood-encode.jsonl")
chart("Encode: time per message",
      "Writing a decoded message back out. Node rebuilds each AVP from names; Go and Blood write back what they read",
      [("Node", "node", pick(enode, "node-diameter-0.10.2")), ("Go", "go", pick(ego, "go-diameter-4.6.0")),
       ("Blood", "blood", pick(eblood, "blood-diameter"))],
      SETS, "encode.svg")
print(f"wrote decode.svg and encode.svg to {out_dir}")
