from pathlib import Path
from shutil import copytree

root = Path(__file__).resolve().parents[1]
copytree(root / "static", root / "public" / "static", dirs_exist_ok=True)
