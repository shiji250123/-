"""Streamlit 入口。界面只展示已确认的数据，缺失值不按零处理。"""
from datetime import date, timedelta

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from charts import bars_3d, concentration_3d, echarts_bars, seat_matrix, trend
from data_loader import (COLS, EXCHANGES, PRODUCTS, daily_summary, fetch_range, fetch_total_volume,
                         local_data, read_table, standardize)

st.set_page_config(page_title="期货席位观察室", page_icon="📊", layout="wide")
st.markdown("""
<style>
[data-testid="stMainBlockContainer"]{max-width:1360px;padding-top:2rem}
[data-testid="stMetric"]{padding:.75rem;border:1px solid #e4eaf0;border-radius:.7rem;background:#fbfcfe}
[data-testid="stMetricValue"]{font-size:1.45rem}
</style>
""", unsafe_allow_html=True)

MODES = ["本地演示数据", "在线抓取", "上传表格 (CSV/Excel)", "上传截图 (JPG/PNG 自动识别)"]
EXAMPLE_DATE = date(2026, 12, 22)


@st.cache_data(ttl=900, show_spinner=False)
def market_volume(exchange, contract, day):
    return fetch_total_volume(exchange, contract, day)


def select_mode(mode):
    st.session_state["source"] = mode


def fallback(message):
    """在线或导入失败时保留当前筛选，同时给出可立即使用的入口。"""
    st.warning(message)
    left, right = st.columns(2)
    left.button("打开离线演示", on_click=select_mode, args=(MODES[0],))
    right.button("改为上传表格", on_click=select_mode, args=(MODES[2],), disabled=st.session_state.get("source") == MODES[2])


@st.cache_resource(show_spinner=False)
def ocr_reader():
    """只有用户点击识别才加载可选依赖和中文模型。"""
    import easyocr
    return easyocr.Reader(["ch_sim", "en"], gpu=False)


def upload_screenshots(contract, first):
    from ocr_parser import recognize

    uploads = st.file_uploader("可一次选择多张持仓截图", type=["jpg", "jpeg", "png"], accept_multiple_files=True)
    settings = []
    for i, item in enumerate(uploads):
        with st.expander(item.name):
            st.image(item, width=260)
            left, right = st.columns(2)
            day = left.date_input("该图交易日", first, key=f"ocr_day_{i}")
            side = right.selectbox("该图榜单", ["多单", "空单", "成交", "跳过"], key=f"ocr_side_{i}")
            settings.append((item, str(day), side))
    if "ocr_candidates" not in st.session_state:
        st.session_state.ocr_candidates = pd.DataFrame(columns=COLS)
    if st.button("自动识别截图", disabled=not uploads):
        try:
            with st.spinner("正在识别。首次可能需要下载中文识别模型…"):
                reader = ocr_reader()
                frames = [recognize(reader, item.getvalue(), day, contract, side) for item, day, side in settings if side != "跳过"]
                st.session_state.ocr_candidates = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS)
                st.session_state.pop("ocr_editor", None)
        except ImportError:
            st.warning("此电脑还没安装可选的 EasyOCR。可以按教程安装，也可以直接在下面手工录入。")
        except Exception:
            st.warning("识别未完成。请检查模型下载或图片清晰度，也可以直接手工录入。")
    st.caption("把每张图片分配给正确的日期和榜单。净仓排行、图例和重复滚屏可以选择「跳过」。下表允许加行或删行。")
    with st.form("confirm_ocr"):
        edited = st.data_editor(st.session_state.ocr_candidates, num_rows="dynamic", hide_index=True, key="ocr_editor",
                                column_config={"指标": st.column_config.SelectboxColumn("指标", options=["多单", "空单", "成交"])})
        confirm = st.form_submit_button("确认数据并生成图表")
    if confirm:
        try:
            filled = edited.dropna(subset=["席位"])
            st.session_state["ocr_confirmed"] = standardize(filled, contract, first)
        except ValueError as error:
            st.warning(str(error))
    return st.session_state.get("ocr_confirmed", pd.DataFrame(columns=COLS))


def obtain(mode, contract, exchange, first, last):
    if mode == MODES[0]:
        kind = st.radio("本地数据", ["模拟演示", "RB2705 公开历史榜单"], horizontal=True, label_visibility="collapsed")
        st.session_state["local_example"] = kind == "模拟演示"
        if kind == "模拟演示":
            st.info("这是模拟数据，供学习旋转图表与理解指标。")
            return local_data("demo_rb2705.csv")
        st.info("RB2705 公开历史多空榜。未披露的席位成交量留空。")
        st.markdown("[历史来源：奇货可查 RB2705 日榜](https://x.qhkch.com/variety/position?code=rb2705&variety=%E8%9E%BA%E7%BA%B9%E9%92%A2)")
        return local_data("history_rb2705.csv")

    if mode == MODES[1]:
        days = pd.bdate_range(first, last).strftime("%Y-%m-%d").tolist()
        if not days:
            fallback("所选日期没有工作日，请调整范围。")
            return pd.DataFrame(columns=COLS)
        if len(days) > 30:
            fallback("每次最多扫描 30 个工作日，请缩短区间。")
            return pd.DataFrame(columns=COLS)
        query = (contract, first, last)
        if st.button("抓取所选日期", type="primary"):
            with st.spinner("正在查询会员龙虎榜，成功结果会缓存在本地…"):
                st.session_state["online_result"] = (query, fetch_range(exchange, contract, days))
        saved = st.session_state.get("online_result")
        if not saved or saved[0] != query:
            st.caption("选择日期后点击抓取。交易所收盘后才可能发布日榜，远月可能没有排名。")
            return pd.DataFrame(columns=COLS)
        result = saved[1]
        if result.failures:
            st.warning("连接失败、超时或接口受限的日期：" + "、".join(result.failures))
        if result.empty_days:
            st.caption("未查到该合约的日期：" + "、".join(result.empty_days))
        if result.data.empty:
            fallback("没有拿到所选合约的排名。可以换日期，或改用本地数据。")
        return result.data

    if mode == MODES[2]:
        upload = st.file_uploader("拖拽 CSV 或 Excel（.xlsx）", type=["csv", "xlsx"])
        template = pd.DataFrame([[str(first), contract, "示例席位", "多单", 100, 5]], columns=COLS)
        st.download_button("下载 CSV 模板", template.to_csv(index=False).encode("utf-8-sig"), "期货席位模板.csv")
        if upload is None:
            return pd.DataFrame(columns=COLS)
        try:
            raw = read_table(upload)
            edited = st.data_editor(raw, hide_index=True, num_rows="dynamic")
            return standardize(edited, contract, first)
        except ValueError as error:
            st.warning(str(error))
        except Exception:
            fallback("表格读取失败，请核对文件格式或使用 CSV 模板。")
        return pd.DataFrame(columns=COLS)

    return upload_screenshots(contract, first)


def fmt(value, signed=False):
    if pd.isna(value):
        return "未披露"
    return (f"{value:+,.0f}" if signed else f"{value:,.0f}") + " 手"


st.title("期货席位观察室")
st.caption("从一座红塔和一座绿塔开始，看看谁持有更多，今天又变了多少。")

with st.sidebar:
    st.header("选择数据")
    mode = st.radio("数据来源", MODES, key="source")
    codes = ["RB", *sorted(code for code in PRODUCTS if code != "RB")]
    product = st.selectbox("期货品种", codes, format_func=lambda code: f"{PRODUCTS[code][0]} · {code.lower()}")
    month_list = ["2705"] + [f"{year % 100:02d}{month:02d}" for year in range(2024, 2031) for month in range(1, 13)
                            if (year, month) != (2027, 5)]
    month = st.selectbox("合约月份", month_list, format_func=lambda value: f"20{value[:2]} 年 {int(value[2:])} 月 · {value}")
    contract = product + month
    exchange = PRODUCTS[product][1]
    st.caption(f"{EXCHANGES[exchange][0]} · {contract}")
    date_mode = st.radio("查看方式", ["日期范围", "单日"], horizontal=True)
    default = (EXAMPLE_DATE - timedelta(days=8), EXAMPLE_DATE) if date_mode == "日期范围" else EXAMPLE_DATE
    selected = st.date_input("交易日期", default, key="period_" + date_mode,
                             min_value=date(2002,1,1), max_value=date(2030,12,31))
    with st.expander("读图颜色"):
        st.write("红色是多单、净多或增仓；绿色是空单、净空或减仓。橙灰或紫色在图例中标出各自用途。")

if isinstance(selected, tuple):
    if len(selected) != 2:
        st.info("请同时选好开始和结束日期。")
        st.stop()
    first, last = selected
else:
    first = last = selected

frame = obtain(mode, contract, exchange, first, last)
if frame.empty:
    st.stop()
if mode != MODES[0]:
    frame = frame[frame["合约"].eq(contract) & frame["日期"].between(str(first), str(last))]
    if frame.empty:
        fallback("没有匹配当前合约和日期的已确认数据，请检查左侧筛选。")
        st.stop()
else:
    st.caption("本地模式固定展示 RB2705。可用下方的回放日期切换交易日。")

summary = daily_summary(frame)
available = summary["日期"].tolist()
picked = st.select_slider("回放日期", available, value=available[-1], key=f"timeline_{mode}_{contract}")
daily = frame[frame["日期"].eq(picked)]
headline = summary[summary["日期"].eq(picked)].iloc[0]
labels = [("前20成交合计", "成交", "成交日增减"), ("前20多单", "多单", "多单日增减"),
          ("前20空单", "空单", "空单日增减"), ("净持仓", "净持仓", "净仓日增减")]
columns = st.columns(5)
market_value = None
if mode == MODES[1]:
    with st.spinner("核对合约总成交量…"):
        market_value = market_volume(exchange, contract, picked)
elif mode == MODES[0] and st.session_state.get("local_example") and pd.notna(headline["成交"]):
    # 模拟合约总量应覆盖模拟上榜成交，也包含一笔虚拟的榜外成交。
    market_value = headline["成交"] + 100_000
columns[0].metric("合约总成交量", fmt(market_value))
for column, (title, value, delta) in zip(columns[1:], labels):
    delta_value = headline[delta]
    column.metric(title, fmt(headline[value]), fmt(delta_value, signed=True) if pd.notna(delta_value) else None)
st.caption("成交合计是成交榜前 20 席名下的披露量。净持仓是前 20 多单合计减前 20 空单合计。少于 20 席时相应合计留空。")
with st.expander("什么是净持仓？"):
    st.write("把多单数减去空单数。大于零叫净多，小于零叫净空。上榜席位的持仓只覆盖公开榜单，同一家期货公司席位下可以有许多客户。")

seats, spread, timeline = st.tabs(["席位三维图", "集中度三维图", "多日趋势"])
with seats:
    st.write("拖拽旋转，滚轮缩放，悬停看手数。净空柱从零线向下。缺一侧的席位不会画出净仓柱。")
    matrix = seat_matrix(daily)
    chosen = st.multiselect("选择要看的指标", list(matrix.columns), default=list(matrix.columns))
    engine = st.radio("绘图方式", ["Plotly（离线可用）", "ECharts GL（加载在线脚本）"], horizontal=True)
    if chosen and not matrix.empty:
        if engine.startswith("Plotly"):
            st.plotly_chart(bars_3d(matrix[chosen]), width="stretch", config={"scrollZoom": True, "displaylogo": False}, key="seats_plot")
        else:
            try:
                components.html(echarts_bars(matrix[chosen]), height=490)
            except Exception:
                st.warning("ECharts GL 暂不可用，请切回 Plotly。")
    else:
        st.info("请至少选择一种有数据的指标。")
with spread:
    st.write("两个有厚度的圆盘分别代表多头与空头。前 5、接下来的 5、剩下的 10 席正好组成该侧前 20。")
    figure = concentration_3d(daily)
    if figure.data:
        st.plotly_chart(figure, width="stretch", config={"scrollZoom": True, "displaylogo": False}, key="concentration_plot")
    else:
        st.info("集中度至少需要一侧完整的前 20 榜单。")
with timeline:
    st.write("紫线是净仓，红色柱是净仓增加，绿色柱是净仓减少。缺值处留空。")
    if len(summary) < 2:
        st.info("至少导入或抓取两个有榜单的交易日，才能看到趋势。")
    else:
        st.plotly_chart(trend(summary), width="stretch", config={"displaylogo": False}, key="trend_plot")
    st.markdown("**近七个收录日的多空手数比**")
    ratio = summary[summary["日期"].le(picked)].tail(7)[["日期", "多空比"]].set_index("日期")
    if ratio["多空比"].notna().any():
        st.line_chart(ratio)
        st.caption("多单 ÷ 空单。大于 1 表示多单较多，小于 1 表示空单较多。")
    else:
        st.info("需要同时披露两侧完整排名，且空单合计大于零。")

with st.expander("查看当天明细或下载"):
    st.dataframe(daily, hide_index=True, width="stretch")
    st.download_button("下载全部已读明细 CSV", frame.to_csv(index=False).encode("utf-8-sig"), f"{frame.iloc[0]['合约']}_席位明细.csv")
