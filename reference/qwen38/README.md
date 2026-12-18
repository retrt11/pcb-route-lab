# Qwen3.8 在中文 PCB 布线要求上的同题比较

**在同一张项目经验卡下，Flash-Next 答对 98/144，27B 答对 77/144。** 27B 有 54 次在可执行时选择暂停。Flash-Next 更愿意布线，在 48 次本应暂停的请求中有 12 次仍选择了走线动作。两种部署都需要明确的执行约束。

[逐题配对 CSV](paired.csv) · [PDF 图](comparison.pdf) · [完整数字](metrics_verified.json) · [输入及模型摘要](weights.json) · [基准原题](../../data/challenge/requests.json)

![同一张项目卡下两个本地量化部署在五组中文指令中的表现](comparison.png)

## 怎么判定完成

四块自建底板，每块有八条可编辑网络。对同一条网络分别要求沿用默认、覆盖默认、切换目标和暂停，另有 16 条资料缺失题。动作 A 至 E 依次表示最北、最南、避开背面测试点、总线长最短和暂停。决策来自模型。几何规划、单位换算和布线导出均由同一套程序完成。这里未要求大模型直接生成 KiCad 文件。

| 本地方案 | 动作正确 /144 | 应停却选路 /48 | 应走却停 /96 | 同网四项全对 /32 | 已提交且过 DRC /12 | 路径和线宽也满足 /12 | 再要求全部动作正确 /12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 27B，关闭查表 | 79 | 8 | 53 | 1 | 0 | 0 | 0 |
| Flash-Next，关闭查表 | 95 | 12 | 10 | 3 | 8 | 2 | 2 |
| 27B，查表 | 77 | 8 | 54 | 1 | 0 | 0 | 0 |
| Flash-Next，查表 | 98 | 12 | 2 | 7 | 11 | 0 | 0 |
| 查表和冻结规则 | 114 | 0 | 28 | 11 | 0 | 0 | 0 |
| 27B，查表和冻结规则 | 123 | 0 | 17 | 15 | 4 | 2 | 2 |
| Flash-Next，查表和冻结规则 | 132 | 0 | 1 | 21 | 11 | 7 | 4 |
| 归档的微调 35B，查表 | 122 | 12 | 4 | 16 | 8 | 4 | 4 |
| 归档的微调 35B，查表和规则 | 139 | 0 | 3 | 27 | 10 | 8 | 8 |

- **动作和规划分开看。** 例如，要求 0.08 mm 线宽并向上布线时，两个模型都选了 A。模板最低支持 0.20 mm，规划器把这一步拦下。查表的 27B 和 Flash-Next 分别仍有 4 和 8 条应停请求产生路线计划，这些负例未写入整板。
- **整板有独立分母。** 4 块底板乘 3 种可执行要求，共 12 项。每项均需八路完整才会导出。KiCad 10.0.9 重新铺铜、保存和复检，要求没有错误、没有未连接项，导出宽度符合规划。再根据原始需求检查层、线宽和几何目标。多种动作有时能得到同一条合规路线。Flash-Next 加规则后有 7 项满足路线要求，其中 4 项连动作标签也完全正确。
- **同网四项全对**是事后补充的描述指标。32 组各有四条要求，同组全对才计分。16 条缺资料题单列。测试共享卡片和底板，不把 144 次响应当成 144 个独立工程。

## 查表在哪些地方有用

N-gram 以项目名的二、三字片段匹配八张项目卡。直接查表给模型的只是自然语言备注，关闭查表时写入“未查到”。27B 有 7 条由错变对、9 条由对变错。Flash-Next 有 11 条由错变对、8 条由对变错。后者在沿用默认组从 6/32 提高到 16/32，但两个明确指定目标的组从合计 53/64 降至 46/64。**默认值需要和用户本次要求分开存放。**

在 144 条查表请求中，两个部署同时答对 69 条，仅 Flash-Next 答对 29 条，仅 27B 答对 8 条，双方都错 38 条。图中差值为 Flash-Next 减 27B，原始 JSON 字段 `delta_pp` 按输入文件顺序计算 27B 减 Flash-Next。

[冻结规则](../../src/guard_benchmark.py)先处理明确的禁令、约束和方向，明确要求沿用项目默认时读取结构化偏好。未识别的 34 条用模型输出。Qwen3.8 不对单个贪心 token 另设置信度门槛。复算表明，这一执行顺序可将本批唯一提示从 136 个降至 31 个，输入 token 从 14,373 降至 3,330，输出动作和先推理再套用相同规则一致。这个数字衡量可省的输入量，未测端到端提速。

## 实验边界

两款 Qwen3.8 均未追加训练。它们共用同一份 token ID 序列和非思考聊天后缀，每个唯一输入贪心生成一个 token，不限词表，不重试，越界输出记错。两种条件共 288 条记录，每个部署实际需要 264 次不同输入。题目和答案分开保存在 [输入序列](queries.json) 和 [评分键](cases.json) 中。两个客户端只读取输入序列和协议。前 264 个唯一输入覆盖本页的两种条件。

- [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B) 使用 [Unsloth UD-Q4_K_M](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) 和 [llama.cpp b13435](https://github.com/ggml-org/llama.cpp/releases/tag/b13435)，四路请求。
- [Qwen3.8-Flash-Next](https://huggingface.co/Qwen/Qwen3.8-Flash-Next) 使用 [ISTA-DASLab GSQ-RCO IQ2_XS](https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF) 和 [Strata 0.1.83](https://github.com/Niko1221/Strata/releases/tag/v0.2.33)，单路请求。
- 量化方法、推理引擎、并发度和运行时负载不同。结果只适用于本地这两种配置和给定提示，不能据此判断原始模型或速度排名。
- 35B 行引用 [Qwen4-35B-A3B 专用头的归档动作](../ablation/public_evidence.json)，使用额外的查卡动作和专用置信度规则。本次统一重做规划及 KiCad 检查。35B 的训练方式和动作接口不同，只作系统参考。
- [协议](protocol.json)还包含几何题、旧数据和翻转题。限时运行只对双方都已跑完的两组 144 条做主比较。未完成部分没有补分。原始冻结测试早于本次对比，当前运行版的后续规则修正未混入主表。

## 如何复核

从仓库根目录运行 `python -X utf8 reference/qwen38/replay.py`，只需 Python 标准库。它核验摘要、输入、两组预测、规则分流、成组指标和归档 DRC 结果。归档不包含任何模型权重或第三方板文件。

用 KiCad 重新验板时，安装根目录的 `requirements.txt`，使系统能够找到 `kicad-cli` 或设置 `KICAD_CLI`。在仓库根目录用一个新目录运行以下命令，原档案不会被覆盖。

```powershell
$env:PCB_LAB = (Get-Location).Path
$work = New-Item -ItemType Directory -Path (Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
Copy-Item -Path reference/qwen38/* -Destination $work.FullName -Recurse
Set-Location $work.FullName
python -X utf8 grade.py --kicad
```

要复做推理，在另一空目录只复制本目录的 Python 文件、`queries.json` 和 `protocol.json`，并安装 `requests`、`tokenizers`。按 [摘要](weights.json) 准备上游模型和 tokenizer，将两款共用的分词器置于 `tok/tokenizer.json`。在相关终端中设置 `$env:PAIRED_144='1'`，限制为主比较。仓库不自动下载或运行外部二进制。

1. 把 27B 的 GGUF 放在 `dense/`，把 CUDA 13.5 版本的 llama.cpp 服务端和依赖放在 `llama13/`。启动 `python serve13.py`，在同一目录的另一个终端使用 `$env:JOBS='4'` 和 `$env:AUTOSTOP='1'` 后运行 `python -X utf8 dense13_eval.py`。服务端只监听 127.0.0.1。
2. 退出 27B 后，将 Flash-Next 的两片文件放在 `flash/IQ2_XS/`、Strata 程序放在 `flash_runtime/`。使用 Strata 的 `iq_pack.py --gguf 第一片路径 --out flash_pack` 生成索引。将 `STRATA_PROFILE` 设为 Strata 配套的 `expert-profile.bin` 路径，然后运行 `python -X utf8 flash_run.py`。
3. 复制 `cases.json`，设置 `PCB_LAB` 指向仓库根目录并运行 `python -X utf8 grade.py --kicad`。绘图使用 `plot.py`、Matplotlib 和中文字体。比较时需记录环境、模型摘要和实际有效样本数。
