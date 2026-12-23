"""三维图与趋势图。默认使用离线可用的 Plotly 图形。"""
from math import cos, pi, sin
import pandas as pd
import plotly.graph_objects as go

from data_loader import ranked

COLORS = {"多单": "#d54846", "空单": "#25825d", "成交": "#6a7b93", "净持仓": "#6f4a9a"}


def seat_matrix(frame):
    """只有多空两侧都披露的席位才计算实际可见净仓。"""
    books = pd.concat([ranked(frame, side) for side in COLORS if side != "净持仓"])
    if books.empty:
        return pd.DataFrame(columns=["多单", "空单", "成交", "净持仓"])
    matrix = books.pivot(index="席位", columns="指标", values="手数").reindex(columns=["多单", "空单", "成交"])
    matrix["净持仓"] = matrix["多单"] - matrix["空单"]
    return matrix.loc[matrix.abs().max(axis=1).sort_values(ascending=False).index]


def _prism(x, y, value):
    """返回长方体的八个顶点。负净仓从零轴向下画。"""
    a, b = x - .29, x + .29
    c, d = y - .28, y + .28
    bottom, top = min(0, value), max(0, value)
    return ([a, b, b, a] * 2, [c, c, d, d] * 2, [bottom] * 4 + [top] * 4)


FACES = ([0, 0, 4, 4, 0, 0, 1, 1, 2, 2, 3, 3],
         [1, 2, 5, 6, 1, 5, 2, 6, 3, 7, 0, 4],
         [2, 3, 6, 7, 5, 4, 6, 5, 7, 6, 4, 7])


def bars_3d(matrix):
    """把每种指标合并为一个网格，降低旋转时的绘制负担。"""
    fig = go.Figure()
    for y, metric in enumerate(matrix.columns):
        groups = ("净多", "净空") if metric == "净持仓" else (metric,)
        for group in groups:
            xs, ys, zs, ii, jj, kk, titles = [], [], [], [], [], [], []
            for x, (seat, row) in enumerate(matrix.iterrows()):
                value = row[metric]
                if pd.isna(value) or (group == "净多" and value < 0) or (group == "净空" and value >= 0):
                    continue
                vx, vy, vz = _prism(x, y, value)
                offset = len(xs)
                xs.extend(vx); ys.extend(vy); zs.extend(vz)
                for target, indices in zip((ii, jj, kk), FACES):
                    target.extend(index + offset for index in indices)
                titles.extend([f"{seat}<br>{metric} {value:,.0f} 手"] * 8)
            if xs:
                color = COLORS.get(group, COLORS["多单" if group == "净多" else "空单"])
                fig.add_trace(go.Mesh3d(
                    x=xs, y=ys, z=zs, i=ii, j=jj, k=kk, color=color,
                    name=group, text=titles, hovertemplate="%{text}<extra></extra>", flatshading=True, showlegend=True,
                    lighting={"ambient": .62, "diffuse": .75, "specular": .14},
                ))
    fig.update_layout(height=500, margin=dict(l=0, r=0, t=0, b=0), legend=dict(orientation="h"),
                      scene=dict(
                          xaxis=dict(title="席位", tickmode="array", tickvals=list(range(len(matrix))), ticktext=list(matrix.index), showbackground=False),
                          yaxis=dict(title="排名指标", tickmode="array", tickvals=list(range(len(matrix.columns))), ticktext=list(matrix.columns)),
                          zaxis=dict(title="手", zeroline=True),
                          aspectmode="manual", aspectratio=dict(x=2.1, y=1, z=1.05),
                          camera=dict(eye=dict(x=1.42, y=1.55, z=1.1)), dragmode="orbit"))
    return fig


def echarts_bars(matrix):
    """可选 ECharts GL 视图。其渲染脚本使用 PyEcharts 的 CDN。"""
    from pyecharts import options as opts
    from pyecharts.charts import Bar3D
    chart = Bar3D(init_opts=opts.InitOpts(width="100%", height="480px", page_title="席位三维柱"))
    fields = matrix.columns.tolist()
    for yi, field in enumerate(fields):
        points = [[xi, yi, int(v)] for xi, v in enumerate(matrix[field]) if pd.notna(v)]
        if not points:
            continue
        chart.add(field, points,
                  xaxis3d_opts=opts.Axis3DOpts(type_="category", data=matrix.index.tolist(), name="席位"),
                  yaxis3d_opts=opts.Axis3DOpts(type_="category", data=fields, name="指标"),
                  zaxis3d_opts=opts.Axis3DOpts(type_="value", name="手"),
                  grid3d_opts=opts.Grid3DOpts(width=150, depth=65, rotate_speed=10),
                  itemstyle_opts=opts.ItemStyleOpts(color=COLORS[field]))
    return chart.render_embed()


def _wedge(center, start, end, color, label, value, share):
    """将圆弧切成小段，拼成带厚度和鼠标提示的圆扇。"""
    steps = max(3, round((end - start) / (2 * pi) * 64))
    angle = [start + (end - start) * k / steps for k in range(steps + 1)]
    ring = [(center + cos(a), sin(a)) for a in angle]
    points = [(center, 0), *ring, (center, 0), *ring]
    layer = len(ring) + 1
    faces = []
    for i in range(1, layer - 1):
        faces.extend([(0, i, i + 1), (layer, layer + i, layer + i + 1),
                      (i, i + 1, layer + i), (i + 1, layer + i, layer + i + 1)])
    for i in (1, layer - 1):
        faces.extend([(0, i, layer), (i, layer, layer + i)])
    return go.Mesh3d(
        x=[x for x, _ in points], y=[y for _, y in points], z=[.24] * layer + [0] * layer,
        i=[x[0] for x in faces], j=[x[1] for x in faces], k=[x[2] for x in faces],
        color=color, name=label, flatshading=True, showlegend=True,
        hovertemplate=f"{label}<br>{value:,.0f} 手 · {share:.1%}<extra></extra>",
        lighting={"ambient": .67, "diffuse": .75},
    )


def concentration_3d(frame):
    """前五、第六至第十、第十一至第二十为互斥区间，可拼成完整圆扇。"""
    fig = go.Figure()
    for side, center, colors in (
        ("多单", -1.26, ["#b73537", "#e2726a", "#f5bcb4"]),
        ("空单", 1.26, ["#236c4d", "#58a483", "#acd9c5"]),
    ):
        book = ranked(frame, side)
        total = book["手数"].sum()
        if len(book) != 20 or not total:
            continue
        angle = pi / 2
        for (start, end), name, color in zip(((0, 5), (5, 10), (10, 20)), ("前 5", "第 6–10", "第 11–20"), colors):
            qty = book.iloc[start:end]["手数"].sum()
            share = qty / total
            next_angle = angle + share * 2 * pi
            if qty:
                fig.add_trace(_wedge(center, angle, next_angle, color, f"{side} · {name}", qty, share))
            angle = next_angle
    fig.update_layout(height=380, margin=dict(l=0,r=0,t=0,b=0), legend=dict(orientation="h"),
                      scene=dict(xaxis=dict(visible=False), yaxis=dict(visible=False), zaxis=dict(visible=False),
                                 aspectmode="manual", aspectratio=dict(x=2.4,y=1,z=.33),
                                 camera=dict(eye=dict(x=.05,y=-1.25,z=1.6)), dragmode="orbit"))
    return fig


def trend(summary):
    """净仓与净仓日变动使用同一手数轴，缺少日期、不完整榜单时留空。"""
    line = go.Figure()
    day = summary["日期"]
    changes = summary["净仓日增减"]
    line.add_bar(x=day, y=changes, name="净仓日增减", marker_color=[COLORS["多单"] if pd.notna(v) and v >= 0 else COLORS["空单"] for v in changes])
    line.add_scatter(x=day, y=summary["净持仓"], name="净持仓", mode="lines+markers", line_color=COLORS["净持仓"], connectgaps=False)
    line.update_layout(height=330, margin=dict(l=10,r=10,t=12,b=10), legend=dict(orientation="h"), yaxis_title="手",
                       xaxis_title="交易日", hovermode="x unified")
    return line
