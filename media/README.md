# 两处短路，AI 能修吗？

[下载 1080p 成片](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/pcb-route-lab.mp4) · [中文字幕](pcb-route-lab.zh-CN.srt) · [封面](cover.png) · [按段旁白](script.json)

[![测试板的两处接地过孔短路](cover.png)](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/pcb-route-lab.mp4)

片长约 2 分 40 秒。影片用真实坐标重新绘制走线，并用归档结果回放实验。画面中的金线表示原有信号线，亮绿色表示修复线或已选路径。蓝绿色圆点表示背面探点，金色圆环表示接地过孔。片中省略了部分无关图层、覆铜和丝印。

| 位置 | 可以核对的证据 |
| --- | --- |
| 00:00 发现短路 | [原始板文件](../data/repair/own_test_003/base.kicad_pcb) 与 [KiCad 报告](../data/repair/own_test_003/base.drc.json) |
| 00:10 局部改线 | [修复记录](../results/repair_bench/own_test_003/report.json) 的 chosen 保存替换点和新增线长，[修复板](../results/repair_bench/own_test_003/corrected/base.kicad_pcb) 保留同名工程规则 |
| 00:31 选择绕障候选 | 同一记录的 edits 存四条候选、原始 logits 和几何筛选结果 |
| 00:41 文件级纠错 | [全部 61 份文件的结果](../results/repair_bench/summary.json) 包含 52 份故障与 9 份对照，外部故障人为注入 |
| 00:56 替换模型排序 | [对照复算](../reference/ablation/replay.py) 的线长只计成功绕障的额外走线，未计整板其余部分 |
| 01:09 自建布线题 | [数据划分](../data/protocol.json) 与 [训练曲线](../reference/run.json) |
| 01:33 四视角与规则基线 | [常规汇总](../results/test_drc_summary.json) 和 [加宽汇总](../results/wide_drc_summary.json) |
| 01:52 经验检索与指令覆盖 | [请求 912 与 913](../results/instructions/router_decisions.json) 共享第 28 号板的 SIG5，改变的是指令 |
| 02:14 指令正确率与整板完成率 | [按板号留出的后半组](../results/instructions/router_summary.json)。项目名和句式有重叠 |
| 02:28 边界与开源 | [在自己的电脑上运行示例](../README.md) |

开头对已有 KiCad 文件做局部纠错。中间的布线考题独立生成八通道模板，不能把两种任务混为同一个分数。样板的模型排序方案多走 2.05036 mm，最短合法路径多走 1.20122 mm，两者均通过本次 KiCad 检查。

## 重建影片

以下步骤使用 Python 3.12、可用的 H.264 编码器和本机 CPU。若只想查看结果，直接下载影片即可。安装依赖后，从仓库根目录新建构建目录。

~~~powershell
python -m pip install -r media/requirements.txt
New-Item -ItemType Directory -Force media/build
Set-Location media/build
~~~

* 将 [sherpa-onnx 的 Kokoro v1.1 中英文模型](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2) 解压到当前构建目录，或将环境变量 KOKORO_DIR 指向包含 model.onnx 和 voices.bin 的目录。所用压缩包的 SHA-256 是 `b78e1ac42b852e839cceaafbe88f66806bf5860992d1d7b9a3f2ad1198427aed`。
* CJK_FONT 指向本机的 [Noto Sans SC 可变字体](https://fonts.google.com/noto/specimen/Noto+Sans+SC) TTF，MONO_FONT 指向粗体等宽字体的文件。若 Windows 已有 NotoSansSC-VF.ttf 和 consolab.ttf，可直接运行。
* [script.json](script.json) 每一项依次包含章节、显示字幕、供语音合成使用的发音文本、句后停顿秒数。第三项用同音字校正部分多音字，只在语音合成时使用。

~~~powershell
python ../fonts.py
python ../evidence.py
python ../narrate.py
python ../sound.py
python ../render.py --preview
python ../render.py --quality 16 --preset medium
~~~

输出包括 evidence.json、带时码的 timeline.json、master.wav、中文 SRT、cover.png、预览拼图和 pcb-route-lab.mp4。媒体文件使用本机字体和 [Kokoro 中文语音模型](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) 的合成旁白，音乐和音效在 [sound.py](sound.py) 中程序生成。不同字体、合成器或编码器版本可能使时长和像素发生小幅变化。

## 参考形式

根据 B 站 [AI 画电路到底靠不靠谱？](https://www.bilibili.com/video/BV1ffJ56oEWk/) 和 [让 AI 设计一块 PCB 板，打样后真能跑起来吗？](https://www.bilibili.com/video/BV18vnn6aEmN/) 的公开简介，采用先展示问题、演示具体操作、再验收结果的讲解方式。本片独立生成画面与声音，所有实验均为数字验证，未打样或上电。
