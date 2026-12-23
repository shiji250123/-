"""AkShare 单日工作进程。标准输出仅用于传回结构化 JSON。"""
from contextlib import redirect_stdout
import json
import math
import re
import sys

# 各交易所由 AkShare 统一成同一组列。每条排名分开读取成交、多单和空单。
RANK_COLUMNS = [
    ("成交", "vol_party_name", "vol", "vol_chg"),
    ("多单", "long_party_name", "long_open_interest", "long_open_interest_chg"),
    ("空单", "short_party_name", "short_open_interest", "short_open_interest_chg"),
]


def number(value):
    try:
        result = float(str(value).replace(",", ""))
        return int(result) if math.isfinite(result) and result.is_integer() else None
    except (TypeError, ValueError):
        return None


def convert(frame, exchange, contract, day):
    """郑商所部分来源使用一位年份，精确匹配之后才统一为四位年月。"""
    keys = {contract}
    product = re.sub(r"\d+$", "", contract)
    if exchange == "CZCE":
        keys.add(product + contract[-3:])
    rows = []
    if len(frame) and "symbol" not in frame:
        raise ValueError("榜单缺少合约字段")
    for record in frame.to_dict("records"):
        rank = number(record.get("rank"))
        if str(record.get("symbol", "")).strip().upper() not in keys or rank is None or not 1 <= rank <= 20:
            continue
        for side, who, quantity, change in RANK_COLUMNS:
            name, size = record.get(who), number(record.get(quantity))
            if isinstance(name, str) and name.strip() not in ("", "合计", "总计") and size is not None and size >= 0:
                rows.append([day, contract, name.strip(), side, size, number(record.get(change))])
    return rows


def fetch(exchange, contract, day):
    product = re.sub(r"\d+$", "", contract)
    compact = day.replace("-", "")
    with redirect_stdout(sys.stderr):
        import akshare as ak
        if exchange in ("SHFE", "INE"):
            frame = ak.futures_rank_table_shfe(date=compact, symbols=product)
        elif exchange == "CZCE":
            frame = ak.futures_rank_table_czce(date=compact)
        elif exchange == "DCE":
            frame = ak.futures_position_rank_dce(date=compact, symbols=product)
        elif exchange == "CFFEX":
            frame = ak.futures_rank_table_cffex(date=compact, symbols=product)
        elif exchange == "GFEX":
            frame = ak.futures_position_rank_gfex(date=compact, symbols=product)
        else:
            raise ValueError("不支持的交易所")
    return convert(frame, exchange, contract, day)


def total_volume(exchange, contract, day):
    """日行情给出全合约成交量，与会员成交榜独立。"""
    compact = day.replace("-", "")
    with redirect_stdout(sys.stderr):
        import akshare as ak
        daily = ak.futures_daily(start_date=compact, end_date=compact, market=exchange)
    if daily.empty or not {"symbol", "volume"}.issubset(daily.columns):
        return None
    symbols = {contract}
    if exchange == "CZCE":
        symbols.add(re.sub(r"\d+$", "", contract) + contract[-3:])
    match = daily[daily["symbol"].astype(str).str.strip().str.upper().isin(symbols)]
    return number(match.iloc[0]["volume"]) if len(match) == 1 else None


if __name__ == "__main__":
    try:
        func = total_volume if len(sys.argv) == 5 and sys.argv[4] == "volume" else fetch
        payload = func(*sys.argv[1:4])
        sys.stdout.buffer.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    except Exception:
        # 主界面按日期汇总失败，第三方异常不会显示在网页。
        sys.exit(1)
