"""Render standalone SVG block materials and embed them in the dashboard stylesheet.

Usage: python build_block_materials.py RB2705席位回放.html
"""
from pathlib import Path
import argparse
import re
from urllib.parse import quote


PALETTES = {
    "short": {
        "base": ("#d9ecfa", "#8ebddd", "#6498c0", "#eaf7ff", "#b7dcf4"),
        "gain": ("#7cbbec", "#3982ba", "#286494", "#a7dafa", "#65a9dd"),
    },
    "long": {
        "base": ("#ffeadb", "#e9af89", "#c8835d", "#fff3e8", "#f3c8a6"),
        "gain": ("#ffc29b", "#d67f51", "#a75030", "#ffd9bd", "#f6a879"),
    },
}
START = "/* BEGIN GENERATED BLOCK MATERIALS */"
END = "/* END GENERATED BLOCK MATERIALS */"


def data_url(view_box, body):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{view_box}">{body}</svg>'
    return f'url("data:image/svg+xml,{quote(svg, safe="")}")'


def face(palette):
    light, front, side, _, _ = palette
    return data_url("0 0 36 12", f"""
      <defs><linearGradient id="front" x2="0" y2="1" gradientUnits="objectBoundingBox">
        <stop stop-color="{light}"/><stop offset="1" stop-color="{front}"/>
      </linearGradient></defs>
      <path fill="url(#front)" d="M0 0H27V12H0Z"/>
      <path fill="{side}" d="M27 0H36V12H27Z"/>
      <path fill="none" stroke="#fff" stroke-opacity=".65" d="M.5 11.5V.5H26.5"/>
      <path fill="none" stroke="#25435b" stroke-opacity=".3" d="M0 11.5H27L36 8"/>
      <path fill="none" stroke="#fff" stroke-opacity=".23" d="M27 10.5L36 7"/>
    """)


def cap(palette):
    light, front, side, top, stud = palette
    return data_url("0 0 36 13", f"""
      <path d="M0 11L9 5H36L27 11V13H0Z" fill="{front}"/>
      <path d="M27 11L36 5V7L27 13Z" fill="{side}"/>
      <path d="M0 11L9 5H36L27 11Z" fill="{top}" stroke="{front}" stroke-width=".55"/>
      <ellipse cx="13" cy="7.3" rx="4" ry="1.9" fill="{side}"/>
      <ellipse cx="24" cy="7.3" rx="4" ry="1.9" fill="{side}"/>
      <ellipse cx="13" cy="6.3" rx="4" ry="1.9" fill="{stud}" stroke="{light}" stroke-width=".55"/>
      <ellipse cx="24" cy="6.3" rx="4" ry="1.9" fill="{stud}" stroke="{light}" stroke-width=".55"/>
    """)


def stylesheet():
    lines = [START]
    for side, tones in PALETTES.items():
        lines.append(f".tower.{side}{{")
        for tone, colors in tones.items():
            lines.extend((
                f"  --brick-{tone}-face:{face(colors)};",
                f"  --brick-{tone}-cap:{cap(colors)};",
            ))
        lines.append("}")
    lines.append("""
.towerbox {
  background:repeating-linear-gradient(to top,transparent 0 19px,#ecf1f6 19px 20px);
  border-bottom-color:#b7c8d6;
}
.tower .stock,.tower.add .delta {
  border:0;
  border-radius:0;
  background:var(--brick-base-face) left bottom / 100% 12px repeat-y;
  box-shadow:2px 1px 4px #24496224;
}
.tower .stock::before,.tower.add .delta::before {
  content:"";
  position:absolute;
  width:100%;
  height:10px;
  left:0;
  top:-9px;
  background:var(--brick-base-cap) bottom / 100% 100% no-repeat;
}
.tower.add .stock::before,.tower:not(.has-stock):not(.overview-tower) .stock::before {display:none}
.tower:not(.has-stock):not(.overview-tower) .stock {box-shadow:none}
.tower.add .delta {
  background-image:var(--brick-gain-face);
}
.tower.add .delta::before {
  background-image:var(--brick-gain-cap);
}
.tower.cut .delta {
  background:repeating-linear-gradient(135deg,#ffffff80 0 3px,color-mix(in srgb,var(--strong) 31%,transparent) 3px 5px);
  box-shadow:none;
}
.seat {
  background:linear-gradient(#fff,#f8fbfd);
}
""".strip())
    lines.append(END)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()
    html = args.html.read_text(encoding="utf-8-sig")
    generated = stylesheet()
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.DOTALL)
    if pattern.search(html):
        updated = pattern.sub(lambda _match: generated, html, count=1)
    elif "</style>" in html:
        updated = html.replace("</style>", generated + "\n</style>", 1)
    else:
        parser.error("Cannot find an inline stylesheet.")
    args.html.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
