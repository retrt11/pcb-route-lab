"""Build local display faces from a Noto Sans SC variable font. No font files are bundled."""
from pathlib import Path
import os
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

source = Path(os.getenv("CJK_FONT", Path(os.getenv("WINDIR",".")) / "Fonts/NotoSansSC-VF.ttf"))
if not source.is_file():
    raise SystemExit("Set CJK_FONT to the Noto Sans SC variable .ttf font file")
font = TTFont(source)
for weight in (840, 555):
    target=Path(f"CN{weight}.ttf")
    instantiateVariableFont(font, {"wght":weight}, inplace=False).save(target)
    print("Prepared",target)
