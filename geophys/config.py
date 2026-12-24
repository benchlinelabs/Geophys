"""Configuración multiplataforma para desarrollo y binarios (Windows Portable/Setup, macOS, Linux)."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

APP_NAME = "Geophys"
APP_SUBTITLE = "Geofísica Aplicada · SEV 1D · Tomografía ERT 2D · Refracción Sísmica · MASW Vs30"


def _is_writable_dir(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _resolve_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _resolve_writable_dir() -> Path:
    env_dir = os.environ.get("GEOPHYS_DATA_DIR")
    if env_dir and _is_writable_dir(Path(env_dir)):
        return Path(env_dir)
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        is_mac_bundle = sys.platform == "darwin" and exe_dir.parts[-2:] == ("Contents", "MacOS")
        is_installed = (
            (exe_dir / "unins000.exe").exists()
            or (exe_dir / ".installed").exists()
            or (is_mac_bundle and str(exe_dir).startswith("/Applications"))
        )
        candidates: list[Path] = []
        if not is_installed and not is_mac_bundle:
            candidates.append(exe_dir / "data")
        if sys.platform == "darwin":
            candidates.append(Path.home() / "Library" / "Application Support" / "Benchline" / "Geophys")
        elif sys.platform.startswith("linux"):
            xdg = os.environ.get("XDG_DATA_HOME")
            candidates.append((Path(xdg) if xdg else Path.home() / ".local" / "share") / "benchline-geophys")
        else:
            local = os.environ.get("LOCALAPPDATA")
            if local:
                candidates.append(Path(local) / "Benchline" / "Geophys")
        candidates.append(Path.home() / ".benchline_geophys")
        candidates.append(Path(tempfile.gettempdir()) / "benchline_geophys")
        for cand in candidates:
            if _is_writable_dir(cand):
                return cand
    base = Path(__file__).resolve().parent.parent / "data"
    if _is_writable_dir(base):
        return base
    fallback = Path(tempfile.gettempdir()) / "benchline_geophys"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


BUNDLE_ROOT = _resolve_root()
PKG_DIR = Path(__file__).resolve().parent
STATIC_DIR = BUNDLE_ROOT / "geophys" / "static" if (BUNDLE_ROOT / "geophys" / "static").exists() else PKG_DIR / "static"
DATA_DIR = _resolve_writable_dir()
DEFAULT_DB_PATH = DATA_DIR / "geophys.db"
