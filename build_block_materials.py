"""Generate standalone 3D bar chart styles and embed them in the dashboard.

Usage: python build_block_materials.py RB2705席位回放.html
"""
from pathlib import Path
import argparse
import re


PALETTES = {
    "short": {
        "base": ("#9ec8e8", "#6ba4d0", "#4b82ae", "#c7e2f5"),
        "gain": ("#4c96d2", "#266ea8", "#1c5482", "#7cb6e6"),
    },
    "long": {
        "base": ("#f3c3a0", "#dc976d", "#bc734a", "#fce0cb"),
        "gain": ("#e58f5e", "#c35d32", "#964322", "#f6b58f"),
    },
}
START = "/* BEGIN GENERATED BLOCK MATERIALS */"
END = "/* END GENERATED BLOCK MATERIALS */"


def stylesheet():
    lines = [START]
    for side, tones in PALETTES.items():
        lines.append(f".tower.{side}{{")
        for tone, (front_top, front_bottom, side_face, top_face) in tones.items():
            lines.extend((
                f"  --bar-{tone}-front-top:{front_top};",
                f"  --bar-{tone}-front-bottom:{front_bottom};",
                f"  --bar-{tone}-side:{side_face};",
                f"  --bar-{tone}-top:{top_face};",
            ))
        lines.append("}")
    lines.append("""
/* Exact 0% / 25% / 50% / 75% / 100% horizontal reference lines aligned to the front face. */
.towerbox {
  background:
    linear-gradient(to top,transparent calc(50% - 1px),#cfdae5 calc(50% - 1px),#cfdae5 50%,transparent 50%),
    linear-gradient(to top,transparent calc(25% - 1px),#e6edf3 calc(25% - 1px),#e6edf3 25%,transparent 25%),
    linear-gradient(to top,transparent calc(75% - 1px),#e6edf3 calc(75% - 1px),#e6edf3 75%,transparent 75%),
    linear-gradient(to top,transparent calc(100% - 1px),#e6edf3 calc(100% - 1px),#e6edf3 100%,transparent 100%);
  border-bottom:1.5px solid #9db1c3;
  margin-top:10px;
}
.tower .stock,.tower.add .delta {
  left:0;
  right:5px;
  border:0;
  border-radius:0;
  background:linear-gradient(to bottom,var(--bar-base-front-top),var(--bar-base-front-bottom));
  box-shadow:inset 1px 0 0 #ffffff40,inset 0 1px 0 #ffffff70;
}
/* 3D orthographic top face: exact dx=5px, dy=4px (tan 51.34° = 1.25). */
.tower .stock::before,.tower.add .delta::before {
  content:"";
  position:absolute;
  left:0;
  right:0;
  bottom:100%;
  height:4px;
  background:var(--bar-base-top);
  transform-origin:left bottom;
  transform:skewX(-51.34deg);
  box-shadow:inset 0 1px 0 #ffffff80;
}
/* 3D orthographic right side face: exact dx=5px, dy=4px (tan 38.66° = 0.80). */
.tower .stock::after,.tower.add .delta::after {
  content:"";
  position:absolute;
  top:0;
  bottom:0;
  left:100%;
  width:5px;
  background:linear-gradient(to bottom,color-mix(in srgb,var(--bar-base-side) 88%,white),var(--bar-base-side));
  transform-origin:left bottom;
  transform:skewY(-38.66deg);
}
.tower.add .stock::before,
.tower:not(.has-stock):not(.overview-tower) .stock::before,
.tower:not(.has-stock):not(.overview-tower) .stock::after {display:none}
.tower:not(.has-stock):not(.overview-tower) .stock {box-shadow:none}
.tower.add .delta {
  background:linear-gradient(to bottom,var(--bar-gain-front-top),var(--bar-gain-front-bottom));
  min-height:1px;
  box-shadow:inset 1px 0 0 #ffffff38,inset 0 1px 0 #ffffff85;
}
.tower.add .delta::before {
  background:var(--bar-gain-top);
}
.tower.add .delta::after {
  background:linear-gradient(to bottom,color-mix(in srgb,var(--bar-gain-side) 88%,white),var(--bar-gain-side));
}
.tower.cut .delta {
  left:0;
  right:5px;
  min-height:0;
  border:1px dashed color-mix(in srgb,var(--strong) 72%,transparent);
  border-radius:0;
  background:repeating-linear-gradient(135deg,#ffffff8c 0 3px,color-mix(in srgb,var(--strong) 22%,transparent) 3px 5px);
  box-shadow:none;
}
.tower.cut .delta::before,.tower.cut .delta::after {display:none}
.tower.is-missing .unknown {right:5px;border-radius:0}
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
