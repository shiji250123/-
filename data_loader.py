"""期货席位数据获取、标准化和本地缓存。"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile

import pandas as pd

ROOT = Path(__file__).resolve().parent
COLS = ["日期", "合约", "席位", "指标", "手数", "日增减"]
SIDES = ("多单", "空单", "成交")
EXCHANGES = {
    "SHFE": ("上期所", "RB螺纹钢 HC热卷 CU铜 AL铝 ZN锌 PB铅 NI镍 SN锡 AU黄金 AG白银 WR线材 SS不锈钢 RU橡胶 FU燃料油 BU沥青 SP纸浆 AO氧化铝 BR合成橡胶 AD铸造铝合金 OP胶版印刷纸 CM瓦楞原纸"),
    "INE": ("上期能源", "SC原油 NR20号胶 LU低硫燃料油 BC国际铜 EC集运欧线"),
    "DCE": ("大商所", "C玉米 CS玉米淀粉 A豆一 B豆二 M豆粕 Y豆油 P棕榈油 FB纤维板 BB胶合板 JD鸡蛋 L聚乙烯 V聚氯乙烯 PP聚丙烯 J焦炭 JM焦煤 I铁矿石 EG乙二醇 RR粳米 EB苯乙烯 PG液化石油气 LH生猪 LG原木 BZ纯苯"),
    "CZCE": ("郑商所", "WH强麦 PM普麦 CF棉花 SR白糖 TA精对苯二甲酸 OI菜籽油 RI早籼稻 MA甲醇 FG玻璃 RS油菜籽 RM菜籽粕 ZC动力煤 JR粳稻 LR晚籼稻 SF硅铁 SM锰硅 CY棉纱 AP苹果 UR尿素 CJ红枣 SA纯碱 PK花生 PF短纤 PX对二甲苯 SH烧碱 PR瓶片 PL丙烯"),
    "CFFEX": ("中金所", "IF沪深300股指 IH上证50股指 IC中证500股指 IM中证1000股指 T十年国债 TF五年国债 TS二年国债 TL三十年国债"),
    "GFEX": ("广期所", "SI工业硅 LC碳酸锂 PS多晶硅 PT铂 PD钯 LI氢氧化锂"),
}
PRODUCTS = {}
for exchange, (_, labels) in EXCHANGES.items():
    for label in labels.split():
        code, title = re.fullmatch(r"([A-Z]+)(.+)", label).groups()
        PRODUCTS[code] = (title, exchange)

NAME_ALIASES = {}
for short in "中信 东证 永安 银河 华泰 高盛 瑞银 一德 国泰君安 中信建投 物产中大 申银万国 瑞达 中辉 国贸 弘业 浙商 光大 五矿 徽商 海证 创元 中财 国信 宝城 建信 中泰 东吴 广发 海通 华闻 南华 中金财富".split():
    NAME_ALIASES[short] = short + "期货"
NAME_ALIASES.update({"方正中期": "方正中期期货", "国投安信": "国投期货", "国投安信期货": "国投期货"})


def normalize_seat(value):
    name = re.sub(r"[（(]代客[）)]$|(?:股份有限公司|有限责任公司|有限公司)$", "", str(value).strip())
    return NAME_ALIASES.get(name, name)


def standardize(raw, contract, default_date=None):
    """兼容中文及常见英文列名。缺失的数值保持为空，重复冲突要求用户核对。"""
    aliases = {
        "交易日": "日期", "数据日期": "日期", "交易日期": "日期", "date": "日期",
        "合约代码": "合约", "contract": "合约", "symbol": "合约",
        "会员简称": "席位", "会员名称": "席位", "期货公司": "席位", "seat": "席位",
        "项目": "指标", "类型": "指标", "metric": "指标",
        "数量": "手数", "持仓量": "手数", "quantity": "手数",
        "增减": "日增减", "增减（手）": "日增减", "change": "日增减",
    }
    df = raw.copy()
    df.columns = [aliases.get(str(c).strip(), str(c).strip()) for c in df.columns]
    if df.columns.duplicated().any():
        raise ValueError("存在重复列名，请按模板检查列头。")
    if "记录类型" in df:
        df = df[df["记录类型"].astype(str).str.strip().isin(["榜单明细", "明细"])].copy()
    if "合约" not in df:
        df["合约"] = contract
    if "日期" not in df:
        df["日期"] = default_date
    if "日增减" not in df:
        df["日增减"] = pd.NA
    if not {"席位", "指标", "手数"}.issubset(df.columns):
        raise ValueError("表格至少需要「席位、指标、手数」三列。可下载页面中的模板。")
    df = df[COLS].copy()
    df["指标"] = df["指标"].astype(str).str.strip().replace({
        "多单持仓": "多单", "空单持仓": "空单", "持买单量": "多单", "持卖单量": "空单",
        "成交量": "成交", "long": "多单", "short": "空单", "volume": "成交",
    })
    df["席位"] = df["席位"].fillna("").map(normalize_seat)
    df = df[df["指标"].isin(SIDES) & ~df["席位"].isin(["", "合计", "总计", "全部"])]
    df["日期"] = pd.to_datetime(df["日期"].astype(str).str.replace(r"^(\d{4})(\d{2})(\d{2})$", r"\1-\2-\3", regex=True), errors="coerce", format="mixed").dt.strftime("%Y-%m-%d")
    df["合约"] = df["合约"].astype(str).str.strip().str.upper()
    for field in ("手数", "日增减"):
        df[field] = pd.to_numeric(df[field].astype(str).str.replace(r"[,，\s]", "", regex=True).str.replace("−", "-"), errors="coerce")
    if df["日期"].isna().any() or df["手数"].isna().any() or (df["手数"] < 0).any():
        raise ValueError("发现日期或手数不合法的明细，请检查空白和负数。")
    keys = COLS[:4]
    df = df.drop_duplicates()
    if df.duplicated(keys).any():
        raise ValueError("同日、同合约、同席位存在冲突记录，请核对后保留一条。")
    return df.sort_values(["日期", "指标", "手数"], ascending=[True, True, False]).reset_index(drop=True)


def read_table(upload):
    """Excel 默认读取首个工作表，CSV 兼容常见的中文编码。"""
    content = upload.getvalue()
    if upload.name.lower().endswith(".xlsx"):
        return pd.read_excel(BytesIO(content), engine="openpyxl")
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return pd.read_csv(BytesIO(content), encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV 编码无法识别，请另存为 UTF-8 或 Excel。")


def local_data(filename):
    """离线样例与公开榜单分开保存，便于区分来源。"""
    return pd.read_csv(ROOT / "data" / filename, dtype={"日期": str})


@dataclass
class OnlineBatch:
    data: pd.DataFrame
    failures: list[str]
    empty_days: list[str]


def _fetch_day(exchange, contract, date):
    """每个请求放到独立进程，超时时可退出第三方网络调用。"""
    cache = ROOT / ".rank-cache" / exchange / contract / f"{date}.json"
    if cache.is_file():
        try:
            cached = pd.DataFrame(json.loads(cache.read_text(encoding="utf-8")), columns=COLS)
            if not cached.empty:
                return cached
        except (OSError, ValueError):
            pass
    result = subprocess.run(
        [sys.executable, str(ROOT / "online_worker.py"), exchange, contract, date],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=22,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    if result.returncode:
        raise OSError("数据源未返回有效结果")
    rows = json.loads(result.stdout)
    if not rows:
        return pd.DataFrame(columns=COLS)
    frame = standardize(pd.DataFrame(rows, columns=COLS), contract, date)
    # 只缓存有效榜单。休市、未披露或连接失败可以在稍后重试。
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache.parent, delete=False) as tmp:
            temp_path = Path(tmp.name)
            tmp.write(frame.to_json(force_ascii=False, orient="records"))
        temp_path.replace(cache)
    except OSError:
        if "temp_path" in locals():
            temp_path.unlink(missing_ok=True)
    return frame


def fetch_range(exchange, contract, days):
    """并发最多三个请求，分开记录空榜和网络失败。"""
    frames, failures, empty_days = [], [], []
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {day: pool.submit(_fetch_day, exchange, contract, day) for day in days}
        for day, job in jobs.items():
            try:
                frame = job.result()
            except (OSError, ValueError, subprocess.SubprocessError):
                failures.append(day)
                continue
            if frame.empty:
                empty_days.append(day)
            else:
                frames.append(frame)
    result = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLS)
    return OnlineBatch(result, failures, empty_days)


def fetch_total_volume(exchange, contract, day):
    """对当前查看日尝试查询全合约成交量，失败时保持缺失。"""
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "online_worker.py"), exchange, contract, day, "volume"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
        return json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def ranked(frame, side):
    """每一侧按自己的排名截取前二十，保留两侧不同的席位集合。"""
    return frame[frame["指标"].eq(side)].sort_values("手数", ascending=False).head(20)


def daily_summary(frame):
    """净仓为前二十多单合计减空单合计，缺任意完整榜单则留空。"""
    records = []
    for day, block in frame.groupby("日期", sort=True):
        books = {side: ranked(block, side) for side in SIDES}
        totals = {side: book["手数"].sum() if len(book) == 20 else None for side, book in books.items()}
        changes = {side: book["日增减"].sum(min_count=20) if len(book) == 20 else None for side, book in books.items()}
        long, short = totals["多单"], totals["空单"]
        both = long is not None and short is not None
        long_move, short_move = changes["多单"], changes["空单"]
        records.append({
            "日期": day, **totals, "净持仓": long - short if both else None,
            "多单日增减": long_move, "空单日增减": short_move,
            "成交日增减": changes["成交"],
            "净仓日增减": long_move - short_move if pd.notna(long_move) and pd.notna(short_move) else None,
            "多空比": long / short if both and short else None,
        })
    return pd.DataFrame(records)
