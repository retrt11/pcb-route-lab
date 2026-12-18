# KiCad 渲染

在项目根目录设置 PCB_LAB 后，使用 KiCad 10.0.9 的 pcb render，参数包括 --width 2304 --height 1296 --quality high --background transparent。文件取自 data/repair/own_test_003 的原板与 results/repair_bench/own_test_003/corrected 下的副本。最短方案由 src/repair.py 对示例板使用 --backend rules 生成。

| 文件 | 输入 | --rotate | --zoom |
|---|---|---|---|
| board.png | 原板 | -32,7,20 | 1.06 |
| angle.png | 模型改线副本 | -51,-4,-18 | 1.04 |
| correct.png | 规则改线副本 | -25,0,-12 | 1.05 |

orbit.py 批量渲染原板 85 个角度。视角图渲染完成后可直接合成。
