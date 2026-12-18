# 我把 AI 关了，线反而更短了？三款千问 PCB 实测

[下载成片](https://github.com/retrt11/pcb-route-lab/releases/download/v1.0.0/PCB-Route-Lab-Mambo.mp4) · [中文字幕](PCB-Route-Lab-Mambo.zh-CN.srt) · [解说词](pieces.json) · [封面](mambo-cover.png)

4 分钟，1920 × 1080，25 帧每秒。使用 [MamboTTS v1.2.1](https://github.com/Tsukimisaka/MamboTTS/releases/tag/v1.2.1) 的曼波中文音色在本地合成解说，推理引擎为 [GPT-SoVITS](https://github.com/RVC-Boss/GPT-SoVITS)。本仓库只提供制作代码、台词与时间轴，不含第三方模型、参考录音或角色素材。第三方资源按其各自条件使用。

## 章节

- 00:00　两处短路，四个报错
- 00:30　四种绕法，哪条能走
- 00:49　关掉模型，线能短多少
- 01:05　52 份故障文件
- 01:22　旧版到底是哪条规矩
- 01:40　三款千问，同一道题
- 02:05　0.08 毫米，谁会停笔
- 02:31　144 条指令的成绩
- 02:48　检查全过，为什么得零分
- 03:05　加上规则再验整板
- 03:28　136 种问题减到 31 种
- 03:46　下载样板与交付复核

## 核查画面与数字

- [原始挑战题](../../data/challenge/requests.json)中第 1、2、12 条对应项目默认、覆盖默认与线宽越界。序号从 1 开始。程序依据模型动作规划路线，局部特写按坐标重绘，纵向间距为便于观察作了放大。示意格仅表示计数。
- [配对结果与规则](../../reference/qwen38/README.md)包含三套本地系统的动作、整板与调用需求。[数据](../../reference/qwen38/metrics_verified.json)可核对画面中的每个分数。35B 使用归档的专项动作头和专用置信度判断。推理引擎和量化不同，分数只适用于这些系统。
- [修复路径](geometry.json)包含两处短路及候选路线。多绕长度合计 2.05036 mm 和 1.20122 mm。两种修复均在 KiCad 10.0.9 中复检。数字样板未打样。

## 重建

在本目录工作。视频环境安装上一级 requirements.txt 及 av，设置 CN_BOLD、CN_REG、MONO 指向本机中文粗体、常规体、等宽字体文件。静态图已提供，[渲染参数](stills.md)和 orbit.py 可重做 KiCad 片头，缺少轨道帧时使用静态图。example.py 读取仓库板卡几何。

语音与视频使用不同的 Python 环境。以下命令在 media/final 目录运行。语音合成在 NVIDIA 显卡上完成。使用与显卡匹配的 PyTorch CUDA 安装，在独立 Python 环境中安装 voice-requirements.txt。prepare_voice.py 下载指定版本的引擎和模型，校验音色包与两个中文模型的哈希，再提取推理需要的文件。使用结巴和拼音转换，不额外下载 G2PW。speak.py 读取 voice-jobs.json 里的 39 段中文口播、随机种子和语速。

~~~bash
python -X utf8 prepare_voice.py
python -X utf8 speak.py
~~~

切换至视频环境后运行下列命令。分段编码时可按设备调整并发进程数。原片使用 7 个进程。不同硬件、推理参数、字体和渲染器可能导致输出有差异。verified.json 记录发布成片的实测参数。orbit.py 在仓库内使用时将 PCB_LAB 设为仓库根目录，KICAD_CLI 设为 KiCad 10 的命令行程序路径。

~~~bash
python -X utf8 mix.py
python -X utf8 film.py
python -X utf8 film.py encode 7
python -X utf8 qa.py
~~~
