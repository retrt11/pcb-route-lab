# PCB Route Lab

在 KiCad 中复现两处短路的定位、局部改线和复检，再用相同的输入比较几何规则、微调模型和中文项目经验表。

[**新版女声演示 · 1 分 47 秒**](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/PCB-Route-Lab-v2.mp4) · [制作脚本](media/recut/) · [原版演示](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/pcb-route-lab.mp4) · [发布包和字幕](https://github.com/retrt11/pcb-route-lab/releases/tag/v1.0.0) · [安装与复现实验](docs/SETUP.md) · [提交自己的预测](benchmark/说明.md)

[![两处短路，AI 能修吗？点击下载中文演示视频](media/recut/cover.png)](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/PCB-Route-Lab-v2.mp4)

**PCB Route Lab** is a local KiCad repair tool and a reproducible benchmark for constrained routing and Chinese instruction following. Replay the published predictions with Python alone. KiCad 10 and two Python packages enable the rule-based demo. Running the Qwen4 model is optional.

## 三分钟上手

使用 Python 3.11 及以上版本，在仓库根目录执行。第一步只用标准库，读取归档预测与设计规则检查（DRC）记录，不需要 GPU、模型或 KiCad。

```bash
python -X utf8 src/benchmark.py
python -X utf8 reference/ablation/replay.py
python -X utf8 reference/qwen38/replay.py
```

安装 [KiCad 10](https://www.kicad.org/download/)，让系统能找到 `kicad-cli`，或将环境变量 `KICAD_CLI` 设为可执行文件的绝对路径。随后可直接修复视频里的自建样板。

```bash
python -m pip install -r requirements.txt
python -X utf8 src/repair.py data/repair/own_test_003/base.kicad_pcb --backend rules
```

检查终端输出的 `before`、`after` 和 `source_preserved`。示例板上有两处短路和两条孔间距错误，修复后为零。每次运行写入 `results/repairs/` 的新目录。只有复检通过才交付 `corrected/` 副本。[输入板](data/repair/own_test_003/base.kicad_pcb) 和 [模型修复板](results/repair_bench/own_test_003/corrected/base.kicad_pcb) 可直接在 KiCad 中对照。

Windows 用户也可以运行 `python -X utf8 src/desktop.py`，点击“载入示例”或选择自己的板。请把工程的同名 `.kicad_pro`、`.kicad_dru` 留在板文件旁，缺失的项目规则无法还原。

| 想做的事 | 运行方式 |
|---|---|
| 只检查，不输出改线 | `python src/repair.py myboard.kicad_pcb --inspect` |
| 保护指定网络 | `python src/repair.py myboard.kicad_pcb --protect-net USB_DP --protect-net USB_DN` |
| 让程序按项目默认值选路 | `python src/run_board.py examples/default.json --dispatch rules` |
| 用本次指令覆盖项目经验 | `python src/run_board.py examples/override.json --dispatch rules` |
| 验证遇到不支持的要求时暂停 | `python src/run_board.py examples/hold.json --dispatch rules` |
| 启用模型进行局部绕障排序 | [装好模型](docs/SETUP.md)后运行 `python src/repair.py myboard.kicad_pcb --backend model` |

## 什么值得交给模型

**修复已有板。** KiCad 定位问题，程序生成候选折线，排序器选路，几何过滤器排除碰撞，再由 KiCad 铺铜、保存并复检。对 6 个随 KiCad 提供的示例设计副本注入了 36 个故障，另有 16 份自建故障板和 9 份正常对照。外部示例板文件未随仓库分发。

| 保持候选和复检流程相同 | 修复成功 | 正常板未改 | 24 份成功绕障板新增线长合计 |
|---|---:|---:|---:|
| 模型排序 | 48/52 | 9/9 | 44.25 mm |
| 首个合法候选 | 48/52 | 9/9 | 38.59 mm |
| **最短合法候选** | **48/52** | **9/9** | **29.07 mm** |

默认采用最短合法候选。它把额外绕行长度缩短了 **34.31%**，全部差异来自自建板。模型组的 48 份成功中，24 份涉及模型排序，另 24 份仅靠规则补断线或改线宽。4 份交由人工。对照使用归档候选，完整排序相同的沿用原结果，顺序不同的重新调用 KiCad 验收。[匿名记录与复算](reference/ablation/)

**按中文指令选路。** [经验卡](examples/experience.json) 记录项目名、自然语言备注和可编辑的方向偏好。查表按项目名的二、三字片段加权匹配。当前指令可以覆盖默认值。相似项目可能误匹配，修改工程前应核对命中的项目名、板号与版本。

| 测试 | 对照 | 结果 |
|---|---|---|
| 后 16 块板的 512 条指令 | 关闭查表 → 精确匹配 → 字符 N-gram | 328 → 389 → 453 条答对 |
| 同批整板任务 | 48 项，提交 28 项，提交的均通过 DRC | 仅 17 项同时满足走线和线宽要求 |
| 另行冻结的 144 条挑战 | 查表与规则 → 查表与微调模型 → 三者结合 | 114 → 122 → 139 条答对 |
| 144 条挑战中的整板任务 | 4 块板 × 3 组可执行要求 | 组合方案完成 8/12 |

512 条指令与早期开发组共享项目和部分表述，存在 64 条相同的模型输入。144 条挑战采用新卡片，仍来自脚本和少量底板。样本相关性使这些成绩不能推算到任意工程。冻结组合先处理明确要求，只对未识别项调用模型，逐项决策不变，冷缓存下去重提示从 136 个减到 31 个，输入从 15,869 减到 3,671 token。这里衡量的是调用需求，未测得等比例的运行时间改善。

![经验查表前后的实测结果](results/pcb_instruction.png)

[下载逐题走线对照页](https://github.com/retrt11/pcb-route-lab/raw/refs/heads/main/reference/qwen38/逐题看走线.html)后用浏览器离线打开，可切换查表和规则，筛选误执行、误停或有分歧的结果。页面按归档动作重建两个选路区段的真实折点，纵向放大。从 [生成脚本](reference/qwen38/viewer.py) 所在目录运行脚本即可重建页面。

**同一批中文要求，换两款本地部署。** [Qwen3.8-Flash-Next 与 27B 的配对实测](reference/qwen38/)中，读取相同项目备注后，两款模型分别答对 98/144 和 77/144。加入同一套冻结规则后升至 132/144 和 123/144。若要求整板上八路动作、路径、线宽和 KiCad 检查全部正确，分别完成 4/12 与 2/12。两种量化与引擎不同，结果仅适用于本次部署。可查看[分组图](reference/qwen38/comparison.png)、[逐题 CSV](reference/qwen38/paired.csv) 与关闭查表的对照。

**固定八通道布线。** 自建 504 块板，每板 16 个窗口，共 8,064 个不同窗口。端点固定，模型给每个窗口选 A–D 行，程序拼接 45° 折线。Qwen4‑35B‑A3B 主干冻结，只更新末端混合器、归一化和 4 个输出词表行，共 4,210,688 个参数。验证损失第 13 轮最低，第 25 轮早停。

| 整板全部通过 | 原始模型 | 微调后 | 直接按行扫描 |
|---|---:|---:|---:|
| 常规单视图 | 0/64 | 44/64 | 64/64 |
| 常规四视图 | 6/64 | 64/64 | 64/64 |
| 加宽加密四视图 | 0/32 | 31/32 | 32/32 |

四视图将原图、水平翻转、垂直翻转和 180° 旋转的分数映回原坐标再平均。每块板只交一份答案，不按 DRC 结果重试。每窗只有一条不穿过过孔的行，扫描规则就能解出，因此这些数字只说明受限任务上的学习效果。[训练记录](reference/run.json) · [评分协议](data/protocol.json) · [常规 DRC 汇总](results/test_drc_summary.json)

![同板原始模型与微调后走线](results/pcb_comparison.png)

## 复核与边界

- 已有板只做局部编辑，支持部分直线绕障、共线缺口和最小线宽。不移动器件，不做原理图推断。自然语言选路目前用于八通道 JSON 模板。
- 通过 DRC 表示通过本次启用的设计规则。阻抗、回流、电气功能、生产工艺与实物可靠性仍需独立审查。项目未做打样验证。
- 评分使用 [冻结规则](src/guard_benchmark.py)，[中间版本](src/guard_regression.py) 和 [当前运行版本](src/guard.py) 包含后续修正。根据失败样例写出的回归测试与冻结评测分开报告。
- [模型权重包](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/pcb-route-lab-weights-v1.0.0.zip) 包含三份局部张量，需配合指定的 [Strata Balanced 模型](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata) 使用。详见 [SHA-256](reference/weights.json)、[视频制作说明](media/README.md) 与 [安装指南](docs/SETUP.md)。

本项目采用 [Apache‑2.0](LICENSE) 开源。依赖和上游素材归各自权利人，详见 [NOTICE](NOTICE)。
