# 期货席位观察室

在 Windows 上双击 `start.bat`。浏览器会打开本机页面。第一次先选「本地演示数据」，可以直接旋转三维图。关闭启动窗口会停止本机应用。

## 文件在哪

| 文件 | 作用 |
|---|---|
| `app.py` | Streamlit 页面、筛选、上传、指标说明 |
| `data_loader.py` | 交易所目录、表格校验、缓存、榜单统计 |
| `online_worker.py` | 独立调用 AkShare，规范各交易所的日榜字段 |
| `charts.py` | Plotly 三维长方体与圆扇、历史趋势、可选 PyEcharts Bar3D |
| `ocr_parser.py` | 截图文字框合并、表格明细候选生成 |
| `data/demo_rb2705.csv` | 标注为模拟的完整多日演示 |
| `data/history_rb2705.csv` | 已核对的公开历史多空榜，缺失字段留空 |
| `requirements.txt` | 核心依赖及推荐版本范围 |
| `requirements-ocr.txt` | 可选 EasyOCR 依赖 |
| `start.bat` | Windows 启动入口 |

## 第一次安装

1. 安装 Python 3.12，安装程序中勾选 **Add Python to PATH**。已有兼容的 Python 时可直接进入下一步。要使用 EasyOCR，优先用 Python 3.12。
2. 在资源管理器打开此目录。双击 **start.bat**。如果目录还未预装依赖，脚本会创建 `.venv` 并联网安装。
3. 等待浏览器打开 **http://127.0.0.1:8501**。若没自动打开，把地址复制到浏览器。先用「模拟演示」试一下图，之后可以断网查看已经安装好的离线演示。
4. 要停止服务，回到终端窗口按 **Ctrl+C**。

如需手动安装，在此目录打开 PowerShell，逐行执行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

在 `py` 命令不存在时，如果系统的 `python --version` 已确认是 Python 3.12，可以将第一行改为 `python -m venv .venv`。如果端口被占用，把手动命令末尾的 `8501` 换成 `8502`。

## 在线抓取

选择品种、合约月份和交易日期范围，点「抓取所选日期」。每次最多请求 30 个工作日。应用按品种自动匹配 AkShare 的交易所日榜接口。成功日榜保存在项目的 `.rank-cache`。若显示连接失败，可重试、缩小日期范围、使用公开历史或上传表格。交易所可能没有公布远月榜单。席位成交榜合计与合约全市场成交量的口径不同。

## 上传表格

在左侧切换到「上传表格」，下载模板。从 Excel 导出 CSV 或上传首个工作表为明细的 `.xlsx`。表头是 `日期,合约,席位,指标,手数,日增减`。每个席位、日期和指标一行，指标用「多单」「空单」「成交」。日期和合约列可省略，页面会用当前选择补上。日增减缺失时留空。要展示完整的前 20 合计，请上传对应指标的二十条排名明细。

## 上传多张截图

截图可直接用于人工录入；自动识别是可选功能。在用 Python 3.12 创建的环境里安装下面的依赖：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ocr.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

1. 左侧选「上传截图」，拖入多张图片。
2. 逐张确认交易日期和榜单类型。净仓榜、合计图和重复截屏可以选「跳过」。
3. 点「自动识别截图」。首次需要下载中文模型。表头和列布局不同的图片可能需要手动补录。
4. 在可编辑预览中核对席位、手数和正负号，删掉重复行，最后点「确认数据并生成图表」。识别过程在本机运行。

## 图怎么读

- 多单用红色，空单用绿色。三维柱从零轴向上，净空柱向下。默认 Plotly 可离线旋转，ECharts GL 需要在线加载渲染脚本。
- 集中度以**各自完整前 20 榜单**为分母。三块分别代表前 5、第 6–10、第 11–20。缺一侧完整榜单时，该侧留空。
- 某个席位仅上榜一侧时，另一侧的持仓未知，席位净仓不做零填充。
- 本地公开历史的较早日期来自[奇货可查](https://x.qhkch.com/variety/position?code=rb2705&variety=%E8%9E%BA%E7%BA%B9%E9%92%A2)。采集时逐日核对日期、合约和多空榜合计。模拟演示是独立数据集。

## 仓库

桌面项目通过 Gitee 的 `origin` 和 GitHub 的 `github` 同步。同一修改提交一次，然后推送这两个远程的 `main`。
