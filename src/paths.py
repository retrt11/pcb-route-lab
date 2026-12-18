"""File locations shared by the model, KiCad CLI and desktop entry points."""
from pathlib import Path
import os
import shutil

WORK = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("STRATA_PCB_ROOT", WORK / ".runtime")).expanduser().resolve()
exe = 'kicad-cli.exe' if os.name == 'nt' else 'kicad-cli'
candidates = [
    os.getenv("KICAD_CLI"), ROOT / "kicad" / "bin" / exe, shutil.which(exe),
    Path(os.getenv('ProgramFiles', 'C:/Program Files')) / 'KiCad/10.0/bin' / exe,
    Path("/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"),
]
KICAD_CLI = next((Path(loc).expanduser().resolve() for loc in candidates
                  if loc and Path(loc).expanduser().is_file()), Path(exe))
