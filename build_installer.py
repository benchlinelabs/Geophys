"""Compila Geophys portable ZIP e instalador Windows (Setup.exe con Inno Setup 6)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from build_portable import build_bundle
from geophys import __version__

ROOT = Path(__file__).resolve().parent


def find_iscc() -> Path | None:
    which_iscc = shutil.which("ISCC") or shutil.which("iscc")
    if which_iscc:
        return Path(which_iscc)
    for c in [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]:
        if c.exists():
            return c
    return None


def main() -> None:
    if "--skip-bundle" not in sys.argv or not (ROOT / "dist" / "Geophys" / "Geophys.exe").exists():
        build_bundle()
    iscc = find_iscc()
    if not iscc:
        raise FileNotFoundError("No se encontró ISCC.exe (Inno Setup 6).")
    subprocess.run([str(iscc), f"/DAppVersion={__version__}", str(ROOT / "installer" / "setup.iss")], cwd=ROOT, check=True)
    print(f"Instalador Geophys generado: {ROOT / 'dist' / f'Geophys-Setup-{__version__}.exe'}")


if __name__ == "__main__":
    main()
