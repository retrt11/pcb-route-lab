"""Background prompts only for keeping the coordinate format local to routing tasks."""
from strata_run import *
TRAIN=[
"Explain what a resistor does in one sentence.","What does PCB stand for?","What does GND stand for?",
"What is a via on a circuit board?","What is the role of a decoupling capacitor?",
"Write a KiCad label for a 3.3 volt supply.","Describe how a two-layer PCB differs from a four-layer PCB.",
"Name one PCB layout tool.","Convert 1 inch to mm. Answer with the number.","Name a common copper color.",
"What is 2 + 2?","Which of A, B, C and D is the last letter?","Return the exact string hello.",
"Explain why a ground plane is useful.","What is the capital of France?","Translate board into Chinese.",
"Summarize the difference between SPI and I2C.","List 3 file formats used by EDA software.",
"Write a small Python loop.", "Write two valid JSON numbers as a list.","Say good morning in Spanish.",
"Why is a conductor electrically conductive?","Describe a through-hole pad.","What is a solder mask?",
"请说出一种常见贴片电阻封装。","请用一句话说明接地层有什么用。","PCB 的阻焊层是什么？",
"你好。","请计算 7 乘以 5。","请用中文概述如何检查电路板连线。",
"请介绍一下 Qwen。","解释一下什么是印制电路板。"]
CHECK=[
"Give the symbol of the chemical element copper.","Give the sum of 17 and 9.",
"Write a five-word sentence about the sea.","Name the capital of Japan. Only its name.",
"Explain the meaning of DRC for a PCB.","What does BOM mean in electronics?",
"What units measure resistance?","Name a common European currency.",
"用中文解释电路板的过孔。","请写下 1 到 5 的数字。","列举两种常见的贴片元件。","你能做什么？"]
def collect_probes():
    extract("format_probes",[encode(p) for p in TRAIN+CHECK])
    (WORK/"data"/"format_probes.json").write_text(json.dumps(dict(train=TRAIN,checks=CHECK),ensure_ascii=False,indent=2),encoding='utf8')
if __name__=="__main__":collect_probes()
