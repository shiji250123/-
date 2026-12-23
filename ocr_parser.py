"""可选截图识别。输出可编辑候选行，禁止直接把识别值发布成图表。"""
import re
from statistics import median

import pandas as pd

from data_loader import COLS


def parse_boxes(results, day, contract, side):
    """按检测框纵向重组表格行，再读取席位与右侧数量。"""
    boxes = []
    for bounds, text, confidence in results:
        if confidence < .25:
            continue
        xs, ys = zip(*bounds)
        boxes.append((min(xs), (min(ys) + max(ys)) / 2, max(ys) - min(ys), text.strip()))
    if not boxes:
        return pd.DataFrame(columns=COLS)
    tolerance = max(5, median(box[2] for box in boxes) * .70)
    lines = []
    for box in sorted(boxes, key=lambda item: item[1]):
        if not lines or abs(box[1] - lines[-1][0][1]) > tolerance:
            lines.append([])
        lines[-1].append(box)
    records = []
    for line in lines:
        text = " ".join(box[3] for box in sorted(line))
        # 适用常见“名次、会员简称、持仓或成交、增减”表格截图。
        # 允许 OCR 漏掉名次和增减，无法判定的行交给用户手工录入。
        match = re.fullmatch(
            r"\s*(?:\d{1,2}[.、]?\s+)?([\u4e00-\u9fff][\u4e00-\u9fff（）()·\s]{1,26}?)\s*"
            r"(\d[\d,，]*)\s*(?:手)?(?:\s+([+\-−]?\d[\d,，]*))?\s*(?:手)?\s*", text)
        if not match:
            continue
        name, qty, delta = match.groups()
        name = re.sub(r"\s+", "", name)
        if name in ("合计", "总计", "持仓量", "成交量"):
            continue
        records.append([day, contract, name, side, qty, delta])
    return pd.DataFrame(records, columns=COLS)


def recognize(reader, image, day, contract, side):
    """从字节读取图片，原图不写入磁盘。"""
    return parse_boxes(reader.readtext(image), day, contract, side)
