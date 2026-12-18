# 安装、运行与复现

所有命令从项目根目录执行。实测系统为 Windows x64、Python 3.14、KiCad 10.0.9，模型端为 CUDA 13 的 Strata 与一块 24 GB 显卡。纯 Python 核验和几何模块可分别使用，运行时没有常驻网络服务。

## 先选运行方式

| 用途 | 必需组件 |
|---|---|
| 检查归档结果、给自己的 JSONL 评分 | Python 3.11+ 标准库 |
| 规则模式、读取板文件和几何检查 | 前项及 `requirements.txt` |
| 实际改板和导出候选 | 前项及 [KiCad 10](https://www.kicad.org/download/) |
| 桌面界面 | 前项及 Tk，Windows 版 Python 安装器中可选 |
| 35B 本地推理 | KiCad、`requirements-model.txt`、下列模型和引擎 |
| 重新优化权重 | 另备 CUDA 版 [PyTorch](https://pytorch.org/get-started/locally/) 与独立输出目录 |

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -X utf8 src/benchmark.py
python -X utf8 reference/ablation/replay.py
python -X utf8 src/check_client.py
python -X utf8 -m unittest discover -s tests -v
```

若终端不能激活虚拟环境，直接用 `.\.venv\Scripts\python.exe` 替换后续命令里的 `python` 即可。不要使用 `python -O`，部分一致性测试使用断言。

## 使用自己的 KiCad 板

如果 `kicad-cli` 不在 PATH 中，请指定可执行文件路径。命令里的示例路径可按实际安装位置调整。

```powershell
$env:KICAD_CLI = "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
& $env:KICAD_CLI version
python -X utf8 src/repair.py data/repair/own_test_003/base.kicad_pcb --inspect
python -X utf8 src/repair.py data/repair/own_test_003/base.kicad_pcb --backend rules
python -X utf8 src/desktop.py
```

每次改板都先复制源板和同名工程规则。程序仅对未锁定、未分组的部分直线段打补丁。可用 `--protect-net NET` 重复指定保护网络。局部修复后要求无错误、无未连接且没有新增警告指纹，并在保存及重铺铜后复检。既有警告仍需阅读。净空达标不代表电流容量合适，最小线宽修正有时不能还原原设计线宽。建议保存独立备份，用原理图复核网络，并人工检查改动。

- `clean` 表示未检出需修改的 DRC 错误，原板不动。
- `manual` 表示没有找到通过验收的候选，检查 `report.json` 中的原因。
- `corrected` 表示副本已写入 `corrected/` 并复检。原件与同名规则的 SHA-256 保存在报告中。

自然语言选路示例见 `examples/`。指令模板支持 8 个通道、每路两个窗口、顶层信号线，以及 0.20–0.36 mm 的线宽区间。经验表支持上侧、下侧、避开背面测试点、最短四类偏好。缺少必要信息时可以停止。不要将私有工程、规则、提示、推理缓存或输出报告提交到公开仓库。

## 载入 Qwen4‑35B‑A3B

1. 将环境变量 `STRATA_PCB_ROOT` 指向外部工作目录，未设置时默认为仓库的 `.runtime`。建议至少留出约 60 GB 可用空间容纳原始模型、独立导出和缓存。自备模型请核对下表哈希。
2. 下载 [Strata Balanced v2 与 PLE](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/main) 和同目录的 `tokenizer/tokenizer.json`。训练链路使用 v2 张量布局。名称带 `v3` 的权重不兼容本次导出。
3. [Strata v0.2.30](https://github.com/Niko1221/Strata/releases/tag/v0.2.30) 的 Windows CUDA 13 资产 `strata-q4-lite-0.1.79-windows-x86_64-cuda-cuda13.tar.gz` 包含实测的 `--jobs` 引擎。保留同包 DLL，可用 `STRATA_ENGINE` 指定可执行文件。读取器来自 [v0.2.33 源码的 terminal/tools](https://github.com/Niko1221/Strata/blob/v0.2.33/terminal/tools/qwen4_strata_reader.py)，单独保存在下方的 `runtime/tools` 中。两个目录分别对应 Python 读取器与原生引擎。
4. 下载 [三份训练权重](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/pcb-route-lab-weights-v1.0.0.zip)，对照 [reference/weights.json](../reference/weights.json) 校验后，解压至新的项目副本根目录。包内已含 `results/` 目录层级，另附许可证与哈希。请避免覆盖自己训练的同名文件。

```text
STRATA_PCB_ROOT/
  model/
    Qwen4-35B-A3B-Balanced.strata
    Qwen4-35B-A3B-PLE-Q4.gguf
    tokenizer/tokenizer.json
  runtime/tools/qwen4_strata_reader.py
  runtime31/strata-q4-lite.exe    (+ DLLs)
```

| 文件 | SHA-256 |
|---|---|
| Balanced v2 | `8f2ee55fe78b42653909e2d21caa8a120e7e9cf055b4af30506b2beca1340be7` |
| PLE Q4 | `2d98fe1c307fa80497dfc5e10ac47afddee0154a210f420431fe51831cda2c60` |
| Python 读取器 | `865e77a4ba87ec00ad95aac9747b42ff8b4400d337f6bab50eabc611106a2dcd` |
| 发布权重导出的几何模型 | `3482a44ac6a4a7addf252d97009a7fd638e56dad20904b244bf4c2dfe30704ee` |

以下命令在原模型旁创建独立的 `Qwen4-35B-A3B-PCB.strata`。如果已有同名模型，导出会停止。运行前先确认目录和权重版本。

```powershell
$env:STRATA_PCB_ROOT = "$PWD\.runtime"
python -m pip install -r requirements-model.txt
python -X utf8 src/export_pack.py results/Qwen4-35B-A3B-PCB.safetensors
python -X utf8 src/repair.py data/repair/own_test_003/base.kicad_pcb --backend model
python -X utf8 src/run_board.py examples/route.json --views 4
python -X utf8 src/run_board.py examples/default.json --dispatch auto
python -X utf8 src/run_board.py examples/override.json --dispatch eager
```

导出时逐段重算校验和，并验证重新解码的张量。几何模型更新末端混合器与 A–D 行；指令权重在同一冻结主干输出上单独载入，五类版本供对照，六类版本增加“查询项目偏好”。`--dispatch auto` 将明确请求交给规则，只有待识别项才送入模型。`eager` 每条均推理，再用同一套规则决定是否执行。`rules` 不加载模型。单独几何模式下规则直接扫描唯一可通行行。几何选路的 `--base` 用于原模型对照。

## 从头重训

请使用独立的干净检出和独立运行目录。保留仓库中原始结果用于对照，不在存有新实验或个人文件的目录直接重训。另建一个实验副本，在其中把原来的 `results` 目录完整移到另一名称，重建空的 `results/instructions` 与 `logs` 目录。切勿将已训练的包解压到这一副本中。准备与上节相同的原始模型、引擎、读取器，外部目录内不放已导出的 PCB 模型和旧缓存。训练和复核顺序如下。

```powershell
python -X utf8 src/collect.py validation fit1 fit2 fit3 fit4
python -X utf8 src/pipeline.py train views export test
python -X utf8 src/drc_audit.py test wide
python -X utf8 src/instruction_pipeline.py
python -X utf8 src/policy_router.py
python -X utf8 src/test_router.py
```

`pipeline.py` 比较六组设置，在验证集上锁定权重、量化和视图选择，然后评估常规、加密留出集。归档的 [几何训练轨迹](../reference/run.json)、[校准](../reference/calibration.json)、[指令锁](../results/instructions/router_lock.json) 便于比对。跨驱动和 PyTorch 版本可能有微小差异。发布前核对的是历史权重及预测，不保证重新训练逐位相同。

外部缺陷实验使用 KiCad 10 随附设计的独立副本。详见 [样本来源与选段约定](../reference/protocol.json) 和 [构造脚本](../src/make_repair_cases.py)。需将六个原设计及同名工程文件按源码中的目录名放入 `STRATA_PCB_ROOT/demo-scan`，先生成每个原始副本对应的 `.drc.json`。该部分还需已生成的整套自建测试板。默认评分只核对匿名记录和随附样板，不会在本机重新创建第三方工程。
