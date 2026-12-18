# 把模型关了，线怎么还短了？

第二版中文短片，约 1 分 47 秒，1080p、30 fps。Qwen3-TTS 1.7B CustomVoice 预设女声 Serena 本地生成普通话旁白。没有使用他人的人声样本，没有使用付费 API。

开场是用 KiCad 逐帧渲染的自建板。铜线按工程折点放大重绘。选路分歧发生在 SIG4。模型优先往上绕，最短可行方案往下绕。两处改线合计，分别比原路径多 2.05036 mm 和 1.20122 mm。两份输出均经 KiCad 10.0.9 复检。演示用了数字板和注入故障，没有实物打样。

[项目和原始数据](https://github.com/retrt11/pcb-route-lab) · [原版和权重](https://github.com/retrt11/pcb-route-lab/releases/tag/v1.0.0) · [逐条评测结果](https://github.com/retrt11/pcb-route-lab/tree/main/reference/qwen38)

## 看哪里

- 00:00 对同一块板换一种选路方法。
- 00:08 两条信号线穿过接地孔。
- 00:25 放大改线，并核对 KiCad 的复检结果。
- 00:47 两张图叠起来，对照线长。
- 00:57 同样的 52 份故障文件，各修好 48 份。24 份只需规则补缺口或修正线宽。
- 01:09 换一块板，先沿用工程习惯，再改变布线要求。示范使用归档请求 912 和 913。
- 01:29 在另一套 4 块底板、12 项整板任务上，微调 35B 配合查表和规则完成 8 项。按八路动作、目标、线宽和 DRC 全部正确计分。

## 制作参考

观察了 [去飞 GoFly 的飞控板验证](https://www.bilibili.com/video/BV18vnn6aEmN/)、[AI 画电路实测](https://www.bilibili.com/video/BV1ffJ56oEWk/) 和 [KiCad 与嘉立创 EDA 实战](https://www.bilibili.com/video/BV17iem6XEDv/) 的公开时间轴画面，并听了前两支开场。借鉴先展示板子、放大问题、直接验证的顺序。片中的工程、画面、音乐、音效和文稿独立制作。

## 复做

在包含本目录文件的工作副本内运行。依赖见仓库 media/requirements.txt，另需可用的 KiCad 10、FFmpeg 与中文字体。项目根目录通过 PCB_LAB 指定，KICAD_CLI、CN_BOLD、CN_REG 和 MONO 分别指定 KiCad 命令与字体文件。

1. geometry.json 保存原板、两种走法和选路记录。boards.json 保存 12 次验板结果。orbit.py 生成片头 85 帧。其余静态视角的 KiCad 参数见 stills.md。
2. pieces.json 保存旁白分句。voice-prompts.json 包含 [千问预设女声模型](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) 的实际台词、语气和采样设置。需另装 qwen-tts 与匹配的 PyTorch，在 voice 目录准备原权重，运行 speak.py 生成 takes。重新采样会影响时长。
3. 使用 mix.py 生成时间轴、字幕与混音。用 film.py 检查画面，执行 python film.py encode 生成视频。运行时会写入当前工作目录。
