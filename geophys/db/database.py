"""Persistencia SQLite y campañas geofísicas de referencia para Benchline Geophys."""

from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from geophys.engine.ert import generate_synthetic_ert
from geophys.engine.sev import forward_schlumberger

DEFAULT_REPORT_CONFIG: dict[str, Any] = {
    "template_style": "informe_geofisico",  # informe_geofisico | ficha_vs30_nsr10 | resumen_ejecutivo
    "project_code": "GEOP-2026-001",
    "contract_ref": "CTO-GEOF-2026-01",
    "revision": "Rev. 0",
    "company_name": "Benchline Geofísica Aplicada",
    "company_subtitle": "Exploración Eléctrica, Sísmica y Microzonificación",
    "company_contact": "Bogotá D.C., Colombia",
    "client_name": "Consorcio Infraestructura Andina",
    "location": "Bogotá D.C. — Corredor Av. Boyacá",
    "geophysicist_name": "Ing. Geofísico / Geotecnista",
    "operator_name": "Cuadrilla Geofísica A",
    "reviewer_name": "Dir. Geotecnia MP 25202",
    "approver_name": "Gerencia Técnica",
    "equipment_sev_ert": "Resistivímetro Multielectrodo 48 ch (ABEM / Syscal)",
    "equipment_seismic": "Sismógrafo 24 canales 24-bit · Geófonos 4.5 / 14 Hz",
    "logo_company_b64": "",
    "logo_client_b64": "",
    "sig_operator_b64": "",
    "sig_reviewer_b64": "",
    "sig_approver_b64": "",
    "notes": "Procesamiento e interpretación conforme a ASTM D6431, ASTM D5777, ASTM D7400 y NSR-10 Título A.2.4.",
}


def merge_report_config(raw: dict[str, Any] | None) -> dict[str, Any]:
    cfg = dict(DEFAULT_REPORT_CONFIG)
    if isinstance(raw, dict):
        for k, v in raw.items():
            if v is not None:
                cfg[k] = v
    return cfg


def _make_sev_readings(rhos: list[float], thicknesses: list[float], ab2_list: list[float]) -> list[dict[str, Any]]:
    import numpy as np
    vals = forward_schlumberger(np.array(ab2_list, dtype=float), rhos, thicknesses)
    return [{"ab2_m": float(a), "rho_app": round(float(v), 2)} for a, v in zip(ab2_list, vals)]


def _make_refraction_spread(v1: float, v2: float, v3: float, z1: float, z2: float, n_geo: int = 16, dx: float = 4.0, elev0: float = 2560.0) -> list[dict[str, Any]]:
    """Genera dromocronas exactas directo y reverso para 3 capas horizontales."""
    ti2 = (2.0 * z1 * math.sqrt(v2 ** 2 - v1 ** 2)) / (v1 * v2) * 1000.0
    ti3 = (
        (2.0 * z1 * math.sqrt(v3 ** 2 - v1 ** 2)) / (v1 * v3)
        + (2.0 * z2 * math.sqrt(v3 ** 2 - v2 ** 2)) / (v2 * v3)
    ) * 1000.0
    x_max = (n_geo - 1) * dx
    out = []
    for i in range(n_geo):
        x = i * dx
        xr = x_max - x
        tf = min(1000.0 * x / v1, ti2 + 1000.0 * x / v2, ti3 + 1000.0 * x / v3) if x > 0 else 0.0
        tr = min(1000.0 * xr / v1, ti2 + 1000.0 * xr / v2, ti3 + 1000.0 * xr / v3) if xr > 0 else 0.0
        out.append({
            "x_m": round(x, 2),
            "elev_m": round(elev0 - 0.03 * x, 2),
            "t_fwd_ms": round(tf, 2),
            "t_rev_ms": round(tr, 2),
        })
    return out


def preset_campaigns() -> dict[str, dict[str, Any]]:
    ab2_std = [1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 15.0, 20.0, 30.0, 40.0, 60.0, 80.0, 100.0]
    return {
        "bogota_intercambiador": {
            "name": "Intercambiador Vial Bogotá D.C. (Av. Boyacá — Cl. 80)",
            "location": "Bogotá D.C. · Sabana Lacustre",
            "client": "Consorcio Infraestructura Andina",
            "crs": "EPSG:9377",
            "aa": 0.15,
            "av": 0.20,
            "sev": {
                "name": "SEV-01 (Schlumberger)",
                "array_type": "schlumberger",
                "n_layers": 3,
                "readings": _make_sev_readings([95.0, 14.0, 380.0], [2.4, 11.5], ab2_std),
            },
            "ert": {
                "name": "ERT-01 · Línea Principal (115 m)",
                "array_type": "wenner",
                "electrode_spacing_m": 5.0,
                "damping_lambda": 0.16,
                "points": generate_synthetic_ert(
                    n_electrodes=24, spacing_m=5.0,
                    layers=[(2.8, 92.0), (11.2, 15.0), (999.0, 420.0)],
                    anomaly_box=(40.0, 75.0, 3.5, 9.0, 11.0),
                ),
            },
            "refraction": {
                "name": "LS-01 · Tendido 60 m (16 geófonos)",
                "n_layers": 3,
                "poisson_nu": 0.32,
                "geophones": _make_refraction_spread(420.0, 1280.0, 2750.0, 2.6, 8.8, n_geo=16, dx=4.0, elev0=2556.0),
            },
            "masw": {
                "name": "MASW-01 · Perfil Sísmico Vs30",
                "n_layers": 5,
                "wavelength_factor": 2.4,
                "dispersion": [
                    {"freq_hz": 4.5, "vr_m_s": 395.0},
                    {"freq_hz": 6.0, "vr_m_s": 330.0},
                    {"freq_hz": 8.0, "vr_m_s": 265.0},
                    {"freq_hz": 10.5, "vr_m_s": 225.0},
                    {"freq_hz": 14.0, "vr_m_s": 195.0},
                    {"freq_hz": 18.0, "vr_m_s": 176.0},
                    {"freq_hz": 24.0, "vr_m_s": 162.0},
                    {"freq_hz": 32.0, "vr_m_s": 155.0},
                    {"freq_hz": 42.0, "vr_m_s": 172.0},
                ],
                "layers": [
                    {"thickness_m": 2.0, "vs_m_s": 195.0},
                    {"thickness_m": 6.0, "vs_m_s": 165.0},
                    {"thickness_m": 7.0, "vs_m_s": 225.0},
                    {"thickness_m": 9.0, "vs_m_s": 340.0},
                    {"thickness_m": None, "vs_m_s": 540.0},
                ],
            },
            "boreholes": [
                {
                    "name": "P-01",
                    "x_m": 25.0,
                    "depth_total_m": 20.0,
                    "water_level_m": 2.4,
                    "strata": [
                        {"depth_from_m": 0.0, "depth_to_m": 1.6, "uscs": "FILL", "description": "Relleno granular"},
                        {"depth_from_m": 1.6, "depth_to_m": 11.5, "uscs": "CH", "description": "Arcilla lacustre blanda"},
                        {"depth_from_m": 11.5, "depth_to_m": 20.0, "uscs": "SC", "description": "Arena densa / arenisca"},
                    ],
                },
                {
                    "name": "P-02",
                    "x_m": 85.0,
                    "depth_total_m": 22.0,
                    "water_level_m": 3.0,
                    "strata": [
                        {"depth_from_m": 0.0, "depth_to_m": 2.4, "uscs": "ML", "description": "Limo arenoso"},
                        {"depth_from_m": 2.4, "depth_to_m": 12.0, "uscs": "CH", "description": "Arcilla gris plástica"},
                        {"depth_from_m": 12.0, "depth_to_m": 22.0, "uscs": "ROCA", "description": "Arenisca fracturada"},
                    ],
                },
            ],
            "report_config": DEFAULT_REPORT_CONFIG,
        },
        "corredor_cordillera": {
            "name": "Corredor Vial Cordillera — Talud en Lutita y Arenisca",
            "location": "Cundinamarca — Vía al Llano K24+300",
            "client": "Concesionaria Vial Oriental",
            "crs": "EPSG:9377",
            "aa": 0.25,
            "av": 0.25,
            "sev": {
                "name": "SEV-02 (Talud Coluvión / Roca)",
                "array_type": "schlumberger",
                "n_layers": 3,
                "readings": _make_sev_readings([145.0, 38.0, 620.0], [3.2, 8.5], ab2_std),
            },
            "ert": {
                "name": "ERT-02 · Corte de Ladera (115 m)",
                "array_type": "wenner",
                "electrode_spacing_m": 5.0,
                "damping_lambda": 0.18,
                "points": generate_synthetic_ert(
                    n_electrodes=24, spacing_m=5.0,
                    layers=[(3.2, 130.0), (9.5, 28.0), (999.0, 640.0)],
                    anomaly_box=(50.0, 82.0, 5.0, 12.0, 16.0),
                ),
            },
            "refraction": {
                "name": "LS-02 · Evaluación de Excavabilidad",
                "n_layers": 3,
                "poisson_nu": 0.26,
                "geophones": _make_refraction_spread(520.0, 1650.0, 3450.0, 3.0, 7.2, n_geo=16, dx=4.0, elev0=1420.0),
            },
            "masw": {
                "name": "MASW-02 · Perfil Sísmico Perfil C",
                "n_layers": 4,
                "wavelength_factor": 2.4,
                "dispersion": [
                    {"freq_hz": 5.0, "vr_m_s": 690.0},
                    {"freq_hz": 7.5, "vr_m_s": 560.0},
                    {"freq_hz": 11.0, "vr_m_s": 465.0},
                    {"freq_hz": 16.0, "vr_m_s": 395.0},
                    {"freq_hz": 24.0, "vr_m_s": 320.0},
                    {"freq_hz": 35.0, "vr_m_s": 260.0},
                ],
                "layers": [
                    {"thickness_m": 3.0, "vs_m_s": 270.0},
                    {"thickness_m": 7.0, "vs_m_s": 430.0},
                    {"thickness_m": 10.0, "vs_m_s": 640.0},
                    {"thickness_m": None, "vs_m_s": 920.0},
                ],
            },
            "boreholes": [],
            "report_config": {**DEFAULT_REPORT_CONFIG, "project_code": "GEOP-2026-018", "location": "Vía al Llano K24+300"},
        },
        "acuifero_aluvial": {
            "name": "Prospección Hidrogeológica — Acuífero Aluvial",
            "location": "Valle del Cauca — Zona Plana",
            "client": "Acueducto Regional del Valle",
            "crs": "EPSG:9377",
            "aa": 0.25,
            "av": 0.25,
            "sev": {
                "name": "SEV-H01 (4 Capas Acuífero)",
                "array_type": "schlumberger",
                "n_layers": 4,
                "readings": _make_sev_readings([45.0, 12.0, 115.0, 18.0], [2.0, 6.0, 22.0], [1.5, 2.5, 4.0, 6.0, 10.0, 15.0, 25.0, 40.0, 60.0, 90.0, 130.0, 180.0]),
            },
            "ert": {
                "name": "ERT-H01 · Lente de Grava Acuífera",
                "array_type": "wenner",
                "electrode_spacing_m": 6.0,
                "damping_lambda": 0.16,
                "points": generate_synthetic_ert(
                    n_electrodes=24, spacing_m=6.0,
                    layers=[(3.0, 48.0), (13.0, 118.0), (999.0, 20.0)],
                    anomaly_box=(45.0, 95.0, 5.0, 12.0, 155.0),
                ),
            },
            "refraction": {
                "name": "LS-H01 · Nivel Freático y Aluvión",
                "n_layers": 3,
                "poisson_nu": 0.34,
                "geophones": _make_refraction_spread(380.0, 1520.0, 2350.0, 3.8, 11.0, n_geo=16, dx=4.5, elev0=985.0),
            },
            "masw": {
                "name": "MASW-H01 · Depósito Aluvial",
                "n_layers": 4,
                "wavelength_factor": 2.4,
                "dispersion": [
                    {"freq_hz": 5.0, "vr_m_s": 370.0},
                    {"freq_hz": 8.0, "vr_m_s": 310.0},
                    {"freq_hz": 12.0, "vr_m_s": 265.0},
                    {"freq_hz": 18.0, "vr_m_s": 228.0},
                    {"freq_hz": 28.0, "vr_m_s": 195.0},
                ],
                "layers": [
                    {"thickness_m": 3.5, "vs_m_s": 210.0},
                    {"thickness_m": 9.5, "vs_m_s": 295.0},
                    {"thickness_m": 12.0, "vs_m_s": 390.0},
                    {"thickness_m": None, "vs_m_s": 480.0},
                ],
            },
            "boreholes": [],
            "report_config": {**DEFAULT_REPORT_CONFIG, "project_code": "GEOP-2026-042", "location": "Valle del Cauca"},
        },
    }


class GeophysDatabase:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS campaigns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    location TEXT DEFAULT '',
                    client TEXT DEFAULT '',
                    crs TEXT DEFAULT 'EPSG:9377',
                    aa REAL DEFAULT 0.15,
                    av REAL DEFAULT 0.20,
                    payload_json TEXT NOT NULL,
                    report_config_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            count = int(conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0])
            if count == 0:
                presets = preset_campaigns()
                for key in ("bogota_intercambiador", "corredor_cordillera"):
                    self._insert_conn(conn, presets[key])

    def _insert_conn(self, conn: sqlite3.Connection, data: dict[str, Any]) -> int:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        rcfg = merge_report_config(data.get("report_config"))
        payload = {
            "sev": data.get("sev") or {},
            "ert": data.get("ert") or {},
            "refraction": data.get("refraction") or {},
            "masw": data.get("masw") or {},
            "boreholes": data.get("boreholes") or [],
        }
        cur = conn.execute(
            """
            INSERT INTO campaigns (name, location, client, crs, aa, av, payload_json, report_config_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                data.get("name", "Campaña Geofísica"),
                data.get("location", ""),
                data.get("client", ""),
                data.get("crs", "EPSG:9377"),
                float(data.get("aa", 0.15)),
                float(data.get("av", 0.20)),
                json.dumps(payload, ensure_ascii=False),
                json.dumps(rcfg, ensure_ascii=False),
                now,
                now,
            ),
        )
        return int(cur.lastrowid)

    def list_campaigns(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT id, name, location, client, crs, aa, av, updated_at FROM campaigns ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def get_campaign(self, cid: int) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()
            if not row:
                return None
            d = dict(row)
            payload = json.loads(d.pop("payload_json") or "{}")
            d.update(payload)
            d["report_config"] = merge_report_config(json.loads(d.pop("report_config_json") or "{}"))
            return d

    def create_campaign(self, data: dict[str, Any]) -> int:
        with self._connect() as conn:
            return self._insert_conn(conn, data)

    def update_campaign(self, cid: int, data: dict[str, Any]) -> bool:
        existing = self.get_campaign(cid)
        if not existing:
            return False
        merged = {**existing, **data}
        rcfg = merge_report_config(merged.get("report_config"))
        payload = {
            "sev": merged.get("sev") or {},
            "ert": merged.get("ert") or {},
            "refraction": merged.get("refraction") or {},
            "masw": merged.get("masw") or {},
            "boreholes": merged.get("boreholes") or [],
        }
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE campaigns
                SET name=?, location=?, client=?, crs=?, aa=?, av=?, payload_json=?, report_config_json=?, updated_at=?
                WHERE id=?
                """,
                (
                    merged.get("name", existing["name"]),
                    merged.get("location", ""),
                    merged.get("client", ""),
                    merged.get("crs", "EPSG:9377"),
                    float(merged.get("aa", 0.15)),
                    float(merged.get("av", 0.20)),
                    json.dumps(payload, ensure_ascii=False),
                    json.dumps(rcfg, ensure_ascii=False),
                    now,
                    cid,
                ),
            )
            return True

    def delete_campaign(self, cid: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM campaigns WHERE id = ?", (cid,))
            return cur.rowcount > 0
