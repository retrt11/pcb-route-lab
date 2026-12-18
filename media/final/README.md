# 我把 AI 关了，线反而更短了？三款千问 PCB 实测

[下载成片](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/PCB-Route-Lab-Hajimi.mp4) · [中文字幕](PCB-Route-Lab-Hajimi.zh-CN.srt) · [解说词](pieces.json) · [封面](hajimi-cover.png)

4 分 05 秒，1920 × 1080，25 帧每秒。解说使用本地 Qwen3-TTS-12Hz-1.7B-CustomVoice 的 Serena 合成，经过变调、节奏编辑和混音。猫咪为代码绘制的原创形象，嘴形随声音振幅运动。未使用他人的录音或视频片段。

## 章节

- 00:00　两处短路，四个报错
- 00:33　四种绕法，哪条能走
- 00:53　关掉模型，线能短多少
- 01:09　52 份故障文件
- 01:25　旧版到底是哪条规矩
- 01:42　三款千问，同一道题
- 02:07　0.08 毫米，谁会停笔
- 02:33　144 条指令的成绩
- 02:51　检查全过，为什么得零分
- 03:11　加上规则再验整板
- 03:36　136 种问题减到 31 种
- 03:54　开源资料与罐头

## 核查画面与数字

- [原始挑战题](../../data/challenge/requests.json)中第 1、2、12 条对应项目默认、覆盖默认与线宽越界。序号从 1 开始。程序依据模型动作规划路线，局部特写按坐标重绘，纵向间距为便于观察作了放大。示意格仅表示计数。
- [配对结果与规则](../../reference/qwen38/README.md)包含三套本地系统的动作、整板与调用需求。[数据](../../reference/qwen38/metrics_verified.json)可核对画面中的每个分数。35B 使用归档的专项动作头和专用置信度判断。推理引擎和量化不同，分数只适用于这些系统。
- [修复路径](geometry.json)包含两处短路及候选路线。多绕长度合计 2.05036 mm 和 1.20122 mm。两种修复均在 KiCad 10.0.9 中复检。数字样板未打样。

## 重建

在本目录工作。视频环境安装上一级 requirements.txt 及 av，设置 CN_BOLD、CN_REG、MONO 指向本机中文粗体、常规体、等宽字体文件。静态图已提供，[渲染参数](stills.md)和 orbit.py 可重做 KiCad 片头，缺少轨道帧时使用静态图。example.py 读取仓库板卡几何。

另建带 CUDA 的 qwen-tts 环境，将官方 Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice 存到 voice 目录并运行 speak.py。回到视频环境依次运行 python mix.py、python film.py、python film.py encode 6、python qa.py。合成语音和字体随平台可能变化。作业产生的 parts 为临时视频段，核验成片后即可移除。
