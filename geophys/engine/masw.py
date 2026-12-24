"""Motor MASW / ReMi y Clasificación Sísmica Vs30 (ASTM D7400 / NSR-10 Título A.2.4 / ASCE 7-22 / Eurocode 8):
Curva de dispersión Rayleigh c_R(f), inversión de perfil Vs(z), media armónica Vs30,
factores de amplificación Fa y Fv (NSR-10 Tablas A.2.4-3 y A.2.4-4), periodo T0 y módulo Gmax."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

# Tablas NSR-10 A.2.4-3 (Fa) y A.2.4-4 (Fv)
_AA_GRID = np.array([0.10, 0.20, 0.30, 0.40, 0.50], dtype=float)
_FA_TABLE = {
    "A": np.array([0.8, 0.8, 0.8, 0.8, 0.8]),
    "B": np.array([1.0, 1.0, 1.0, 1.0, 1.0]),
    "C": np.array([1.2, 1.2, 1.1, 1.0, 1.0]),
    "D": np.array([1.6, 1.4, 1.2, 1.1, 1.0]),
    "E": np.array([2.5, 1.7, 1.2, 0.9, 0.9]),
}
_FV_TABLE = {
    "A": np.array([0.8, 0.8, 0.8, 0.8, 0.8]),
    "B": np.array([1.0, 1.0, 1.0, 1.0, 1.0]),
    "C": np.array([1.7, 1.6, 1.5, 1.4, 1.3]),
    "D": np.array([2.4, 2.0, 1.8, 1.6, 1.5]),
    "E": np.array([3.5, 3.2, 2.8, 2.4, 2.4]),
}


def classify_nsr10_vs30(vs30: float, aa: float = 0.15, av: float = 0.20) -> dict[str, Any]:
    """Clasifica el Perfil de Suelo según NSR-10 A.2.4-1 / ASCE 7-22 y calcula Fa y Fv interpolados."""
    if vs30 >= 1500.0:
        cls, desc = "A", "Perfil de roca competente (Vs30 ≥ 1500 m/s)"
        ec8 = "A (Roca)"
    elif vs30 >= 760.0:
        cls, desc = "B", "Perfil de roca de rigidez media (760 ≤ Vs30 < 1500 m/s)"
        ec8 = "A / B (Roca / suelo muy denso)"
    elif vs30 >= 360.0:
        cls, desc = "C", "Perfiles de suelos muy densos o roca blanda (360 ≤ Vs30 < 760 m/s)"
        ec8 = "B (Depósito muy denso)"
    elif vs30 >= 180.0:
        cls, desc = "D", "Perfiles de suelos rígidos (180 ≤ Vs30 < 360 m/s)"
        ec8 = "C (Depósito denso a medio)"
    else:
        cls, desc = "E", "Perfil de suelo blando (Vs30 < 180 m/s — revisar potencial F)"
        ec8 = "D (Suelo blando)"

    aa_c = float(np.clip(aa, 0.10, 0.50))
    av_c = float(np.clip(av, 0.10, 0.50))
    fa = float(np.interp(aa_c, _AA_GRID, _FA_TABLE[cls]))
    fv = float(np.interp(av_c, _AA_GRID, _FV_TABLE[cls]))
    return {
        "site_class_nsr10": cls,
        "site_class_asce7": cls,
        "site_class_ec8": ec8,
        "description": desc,
        "aa": round(float(aa), 3),
        "av": round(float(av), 3),
        "fa": round(fa, 3),
        "fv": round(fv, 3),
    }


def compute_vs30_from_layers(layers: list[dict[str, Any]], depth_ref_m: float = 30.0) -> tuple[float, float, list[dict[str, Any]]]:
    """Calcula Vs30 exacto por media armónica ponderada en los primeros 30 m (NSR-10 A.2.4.3)."""
    z = 0.0
    t_sum = 0.0
    out_layers: list[dict[str, Any]] = []
    last_vs = 350.0
    for idx, lay in enumerate(layers):
        vs = max(40.0, float(lay.get("vs_m_s", 250.0)))
        last_vs = vs
        thk = lay.get("thickness_m")
        if thk is None or float(thk) <= 0:
            thk_eff = max(0.0, depth_ref_m - z)
            z_bot_show = max(depth_ref_m, z + 5.0)
        else:
            thk_val = float(thk)
            thk_eff = max(0.0, min(depth_ref_m, z + thk_val) - z)
            z_bot_show = z + thk_val

        t_layer = thk_eff / vs
        t_sum += t_layer
        # Densidad estimada y Gmax = ρ · Vs² (MPa)
        rho = min(2550.0, max(1550.0, 1450.0 + 0.72 * min(vs, 1400.0)))
        gmax_mpa = (rho * (vs ** 2)) / 1e6
        out_layers.append({
            "layer": idx + 1,
            "depth_from_m": round(z, 2),
            "depth_to_m": round(z_bot_show, 2),
            "thickness_m": round(float(thk), 2) if thk is not None else None,
            "d_in_30m": round(thk_eff, 2),
            "vs_m_s": round(vs, 1),
            "travel_time_s": round(t_layer, 5),
            "density_kg_m3": round(rho, 0),
            "gmax_mpa": round(gmax_mpa, 1),
            "liquefaction_flag": bool(z < 15.0 and vs < 200.0),
        })
        z = z_bot_show

    if z < depth_ref_m:
        rem = depth_ref_m - z
        t_sum += rem / last_vs
    vs30 = depth_ref_m / max(t_sum, 1e-6)
    return vs30, t_sum, out_layers


def solve_masw(
    dispersion_points: list[dict[str, Any]],
    layers_input: list[dict[str, Any]] | None = None,
    aa: float = 0.15,
    av: float = 0.20,
    n_layers: int = 5,
    wavelength_factor: float = 2.4,
) -> dict[str, Any]:
    """Procesa curva de dispersión Rayleigh c_R(f) -> inversión por longitud de onda (z ≈ λ / k)
    y calcula perfil Vs(z), Vs30 (NSR-10 A.2.4), Fa, Fv, periodo T0 y módulo de corte Gmax."""
    clean_disp = sorted(
        [
            {
                "freq_hz": float(p.get("freq_hz", p.get("f", 10.0))),
                "vr_m_s": float(p.get("vr_m_s", p.get("c_m_s", 220.0))),
            }
            for p in dispersion_points
            if float(p.get("freq_hz", p.get("f", 0.0))) > 0 and float(p.get("vr_m_s", p.get("c_m_s", 0.0))) > 0
        ],
        key=lambda r: r["freq_hz"],
    )

    disp_out = []
    for p in clean_disp:
        lam = p["vr_m_s"] / p["freq_hz"]
        z_eff = lam / max(1.8, min(3.2, float(wavelength_factor)))
        # Relación de onda Rayleigh: Vs ≈ Vr / 0.92 (para ν ≈ 0.25–0.35)
        vs_app = p["vr_m_s"] / 0.92
        disp_out.append({
            "freq_hz": round(p["freq_hz"], 2),
            "vr_m_s": round(p["vr_m_s"], 1),
            "wavelength_m": round(lam, 2),
            "z_eff_m": round(z_eff, 2),
            "vs_apparent_m_s": round(vs_app, 1),
        })

    # Si no se pasan capas manuales, invertir automáticamente desde la curva de dispersión ordenada por z_eff
    if layers_input and len(layers_input) >= 2:
        lay_raw = layers_input
    elif len(disp_out) >= 3:
        by_z = sorted(disp_out, key=lambda d: d["z_eff_m"])
        zs = np.array([d["z_eff_m"] for d in by_z], dtype=float)
        vss = np.array([d["vs_apparent_m_s"] for d in by_z], dtype=float)
        n_l = max(3, min(7, int(n_layers)))
        z_max = max(30.0, float(zs[-1]))
        edges = np.linspace(0.0, min(30.0, z_max), n_l)
        lay_raw = []
        for i in range(n_l):
            z0 = float(edges[i])
            z1 = float(edges[i + 1]) if i + 1 < n_l else None
            z_mid = 0.5 * (z0 + z1) if z1 is not None else min(34.0, z0 + 4.0)
            vs_est = float(np.interp(z_mid, zs, vss))
            lay_raw.append({
                "thickness_m": round(z1 - z0, 2) if z1 is not None else None,
                "vs_m_s": round(vs_est, 1),
            })
    else:
        return {"error": "Se requieren al menos 3 puntos de dispersión MASW o 2 capas Vs(z).", "layers": []}

    vs30, t30, layers_out = compute_vs30_from_layers(lay_raw, depth_ref_m=30.0)
    nsr = classify_nsr10_vs30(vs30, aa=aa, av=av)

    # Periodo fundamental del perfil de 30 m: T0 = 4 · Σ(d_i / Vs_i) = 4 · t30 (aprox. depósito sobre basamento)
    t0_s = 4.0 * t30
    # Predicción física de curva de dispersión Rayleigh c_R(f) mediante kernel de sensibilidad de profundidad (Park et al. 1999)
    rms_disp = 0.0
    if disp_out:
        z_grid = np.linspace(0.25, 45.0, 180)
        vs_grid = np.empty_like(z_grid)
        for gi, zv in enumerate(z_grid):
            v_match = layers_out[-1]["vs_m_s"]
            for lr in layers_out:
                if lr["depth_from_m"] <= zv <= lr["depth_to_m"]:
                    v_match = lr["vs_m_s"]
                    break
            vs_grid[gi] = v_match

        errs = []
        for d in disp_out:
            z_q = max(0.8, float(d["z_eff_m"]))
            # Kernel Rayleigh centrado en z ≈ λ / 2.4 con decaimiento exponencial
            sig = max(0.9, 0.38 * z_q)
            w = np.exp(-0.5 * ((z_grid - z_q) / sig) ** 2)
            vs_eff = float(np.sum(w * vs_grid) / max(float(np.sum(w)), 1e-9))
            vr_calc = 0.92 * vs_eff
            d["vr_calc_m_s"] = round(vr_calc, 1)
            errs.append((vr_calc - d["vr_m_s"]) / max(d["vr_m_s"], 1.0))
        rms_disp = float(np.sqrt(np.mean(np.square(errs))) * 100.0)

    return {
        "vs30_m_s": round(vs30, 1),
        "t30_s": round(t30, 4),
        "t0_s": round(t0_s, 3),
        "rms_disp_pct": round(rms_disp, 2),
        "nsr10": nsr,
        "liquefaction_alert": any(l["liquefaction_flag"] for l in layers_out),
        "layers": layers_out,
        "dispersion": disp_out,
    }
