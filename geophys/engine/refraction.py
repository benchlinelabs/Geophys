"""Motor de Refracción Sísmica (ASTM D5777):
Curvas tiempo-distancia (dromocronas directo/reverso), Método de Tiempo de Intercepto,
Método Recíproco Generalizado (GRM / Plus-Minus Hagedoorn) y excavabilidad Caterpillar (D8/D9/D10/D11)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np


def classify_rippability(vp_m_s: float) -> dict[str, str]:
    """Clasificación de excavabilidad Caterpillar (Handbook of Ripping) y grado de meteorización."""
    if vp_m_s < 550.0:
        return {"excavability": "Excavación directa (retroexcavadora)", "cat_tractor": "Suelo blando / relleno", "weathering": "Grado VI — Suelo residual / depósito"}
    if vp_m_s < 1100.0:
        return {"excavability": "Ripable fácil", "cat_tractor": "CAT D8R / D9R (Ripable)", "weathering": "Grado V — Saprolito / suelo muy compacto"}
    if vp_m_s < 1850.0:
        return {"excavability": "Ripable moderado", "cat_tractor": "CAT D9R / D10T (Ripable)", "weathering": "Grado IV — Roca altamente meteorizada"}
    if vp_m_s < 2450.0:
        return {"excavability": "Marginal / martillo hidráulico", "cat_tractor": "CAT D10T / D11T (Marginal)", "weathering": "Grado III — Roca moderadamente fracturada"}
    if vp_m_s < 3100.0:
        return {"excavability": "Marginal extremo / pre-voladura", "cat_tractor": "CAT D11T (Límite)", "weathering": "Grado II — Roca levemente meteorizada"}
    return {"excavability": "No ripable — Requiere voladura", "cat_tractor": "Voladura controlada", "weathering": "Grado I — Roca fresca competente"}


def _fit_line(x: np.ndarray, t_ms: np.ndarray) -> tuple[float, float, float]:
    """Ajusta t(ms) = ti + (1000/V)·x; retorna (V m/s, ti ms, R²)."""
    if len(x) < 2:
        return 500.0, 0.0, 0.0
    slope, intercept = np.polyfit(x, t_ms, 1)
    v = 1000.0 / max(float(slope), 1e-4)
    pred = slope * x + intercept
    ss_res = float(np.sum((t_ms - pred) ** 2))
    ss_tot = float(np.sum((t_ms - np.mean(t_ms)) ** 2))
    r2 = 1.0 - ss_res / max(ss_tot, 1e-9)
    return v, float(intercept), max(0.0, min(1.0, r2))


def _segment_traveltimes(x: np.ndarray, t_ms: np.ndarray, n_layers: int = 3) -> list[dict[str, Any]]:
    """Segmenta óptimamente una dromocrona en 2 o 3 tramos lineales por mínimos cuadrados (búsqueda exacta de quiebres)."""
    n = len(x)
    n_lay = 2 if n < 7 else max(2, min(3, int(n_layers)))
    best_cost = 1e18
    best_cuts: tuple[int, ...] = ()

    if n_lay == 2:
        for k1 in range(2, n - 1):
            v1, i1, _ = _fit_line(x[:k1], t_ms[:k1])
            v2, i2, _ = _fit_line(x[k1:], t_ms[k1:])
            if v2 <= v1 * 1.12:
                continue
            p1 = (1000.0 / v1) * x[:k1] + i1
            p2 = (1000.0 / v2) * x[k1:] + i2
            cost = float(np.sum((t_ms[:k1] - p1) ** 2) + np.sum((t_ms[k1:] - p2) ** 2))
            if cost < best_cost:
                best_cost = cost
                best_cuts = (k1,)
    else:
        for k1 in range(2, n - 3):
            for k2 in range(k1 + 2, n - 1):
                v1, i1, _ = _fit_line(x[:k1], t_ms[:k1])
                v2, i2, _ = _fit_line(x[k1:k2], t_ms[k1:k2])
                v3, i3, _ = _fit_line(x[k2:], t_ms[k2:])
                if v2 <= v1 * 1.12 or v3 <= v2 * 1.12:
                    continue
                p1 = (1000.0 / v1) * x[:k1] + i1
                p2 = (1000.0 / v2) * x[k1:k2] + i2
                p3 = (1000.0 / v3) * x[k2:] + i3
                cost = float(
                    np.sum((t_ms[:k1] - p1) ** 2)
                    + np.sum((t_ms[k1:k2] - p2) ** 2)
                    + np.sum((t_ms[k2:] - p3) ** 2)
                )
                if cost < best_cost:
                    best_cost = cost
                    best_cuts = (k1, k2)

    if not best_cuts:
        mid = max(2, n // 2)
        best_cuts = (mid,)

    bounds = [0, *best_cuts, n]
    segs = []
    for idx in range(len(bounds) - 1):
        a, b = bounds[idx], bounds[idx + 1]
        v, ti, r2 = _fit_line(x[a:b], t_ms[a:b])
        if idx == 0:
            # Onda directa parte de t(0)=0
            v = float(1000.0 * np.sum(x[a:b] ** 2) / max(np.sum(x[a:b] * t_ms[a:b]), 1e-6))
            ti = 0.0
        segs.append({
            "layer": idx + 1,
            "vp_m_s": round(v, 1),
            "ti_ms": round(max(0.0, ti), 3),
            "r2": round(r2, 4),
            "x_from_m": round(float(x[a]), 2),
            "x_to_m": round(float(x[b - 1]), 2),
        })
    return segs


def solve_refraction(
    geophones: list[dict[str, Any]],
    n_layers: int = 3,
    poisson_nu: float = 0.30,
) -> dict[str, Any]:
    """Resuelve dromocronas directo/reverso, espesores por tiempo de intercepto y perfil 2D GRM Plus-Minus."""
    clean = sorted(
        [
            {
                "x_m": float(g.get("x_m", g.get("x", 0.0))),
                "t_fwd_ms": float(g.get("t_fwd_ms", g.get("t_dir_ms", 0.0))),
                "t_rev_ms": float(g.get("t_rev_ms", 0.0)),
                "elev_m": float(g.get("elev_m", 0.0)),
            }
            for g in geophones
        ],
        key=lambda r: r["x_m"],
    )
    if len(clean) < 5:
        return {"error": "Se requieren al menos 5 geófonos para análisis de refracción sísmica.", "layers": []}

    x = np.array([c["x_m"] for c in clean], dtype=float)
    x_len = float(x[-1] - x[0])
    x_fwd = x - x[0]
    t_fwd = np.array([c["t_fwd_ms"] for c in clean], dtype=float)
    t_rev = np.array([c["t_rev_ms"] for c in clean], dtype=float)
    has_rev = bool(np.any(t_rev > 0))

    # Excluir el punto del disparo (x=0, t=0) en el ajuste para evitar singularidad
    mask_f = (x_fwd > 0) & (t_fwd > 0)
    segs_fwd = _segment_traveltimes(x_fwd[mask_f], t_fwd[mask_f], n_layers=n_layers)

    segs_rev = []
    if has_rev:
        x_rev = x[-1] - x
        order_r = np.argsort(x_rev)
        xr_s = x_rev[order_r]
        tr_s = t_rev[order_r]
        mask_r = (xr_s > 0) & (tr_s > 0)
        if int(np.sum(mask_r)) >= 4:
            segs_rev = _segment_traveltimes(xr_s[mask_r], tr_s[mask_r], n_layers=len(segs_fwd))

    # Combinación de velocidades verdaderas (media armónica V2 = 2*V2d*V2u/(V2d+V2u) para refractor buzante)
    layers_out: list[dict[str, Any]] = []
    v_true = []
    ti_avg = []
    dip_deg = 0.0
    for i, sf in enumerate(segs_fwd):
        vf = float(sf["vp_m_s"])
        tif = float(sf["ti_ms"])
        if i < len(segs_rev):
            vr = float(segs_rev[i]["vp_m_s"])
            tir = float(segs_rev[i]["ti_ms"])
            vt = (2.0 * vf * vr) / max(vf + vr, 1e-6)
            ti_m = 0.5 * (tif + tir)
            if i == 1 and len(v_true) >= 1:
                # Ángulo de buzamiento aproximado α = 0.5*(arcsin(V1/Vd) - arcsin(V1/Vu))
                v1 = v_true[0]
                dip_deg = math.degrees(0.5 * (math.asin(min(0.99, v1 / max(vf, v1 + 1))) - math.asin(min(0.99, v1 / max(vr, v1 + 1)))))
        else:
            vt = vf
            ti_m = tif
        v_true.append(vt)
        ti_avg.append(ti_m)

    # Profundidades exactas por método de Tiempo de Intercepto
    z_list: list[float | None] = []
    z1 = 0.0
    if len(v_true) >= 2:
        v1, v2 = v_true[0], max(v_true[1], v_true[0] * 1.05)
        ti2_s = ti_avg[1] / 1000.0
        z1 = (ti2_s * v1 * v2) / (2.0 * math.sqrt(max(v2 ** 2 - v1 ** 2, 1.0)))
        z_list.append(z1)
    if len(v_true) >= 3:
        v1, v2, v3 = v_true[0], max(v_true[1], v_true[0] * 1.05), max(v_true[2], v_true[1] * 1.05)
        ti3_s = ti_avg[2] / 1000.0
        term1 = (2.0 * z1 * math.sqrt(max(v3 ** 2 - v1 ** 2, 1.0))) / (v1 * v3)
        rem = max(0.0, ti3_s - term1)
        z2 = (rem * v2 * v3) / (2.0 * math.sqrt(max(v3 ** 2 - v2 ** 2, 1.0)))
        z_list.append(z2)
    z_list.append(None)

    z_cum = 0.0
    for i, vp in enumerate(v_true):
        thk = z_list[i] if i < len(z_list) else None
        z_bot = (z_cum + thk) if thk is not None else None
        # Estimación de densidad ρ (Gardner / empírica) y Módulo Dinámico Ed
        rho_kg = min(2650.0, max(1650.0, 1500.0 + 0.36 * vp))
        nu = max(0.18, min(0.45, float(poisson_nu)))
        ed_mpa = (rho_kg * (vp ** 2) * (1.0 + nu) * (1.0 - 2.0 * nu) / max(1.0 - nu, 1e-4)) / 1e6
        rip = classify_rippability(vp)
        layers_out.append({
            "layer": i + 1,
            "vp_m_s": round(vp, 1),
            "ti_ms": round(ti_avg[i], 3),
            "thickness_m": round(thk, 2) if thk is not None else None,
            "depth_from_m": round(z_cum, 2),
            "depth_to_m": round(z_bot, 2) if z_bot is not None else None,
            "ed_mpa": round(ed_mpa, 1),
            "excavability": rip["excavability"],
            "cat_tractor": rip["cat_tractor"],
            "weathering": rip["weathering"],
        })
        if z_bot is not None:
            z_cum = z_bot

    # Perfil 2D de refractor por Método Plus-Minus (Hagedoorn / GRM simplificado)
    t_ab = float(t_fwd[-1]) if t_fwd[-1] > 0 else float(t_rev[0])
    v1_use = v_true[0]
    v2_use = v_true[1] if len(v_true) >= 2 else v1_use * 2.0
    v3_use = v_true[2] if len(v_true) >= 3 else None
    grm_profile: list[dict[str, Any]] = []
    cos_ic = math.sqrt(max(1.0 - (v1_use / max(v2_use, v1_use + 1.0)) ** 2, 0.05))

    for c in clean:
        xm = c["x_m"]
        elev = c["elev_m"]
        if has_rev and c["t_fwd_ms"] > 0 and c["t_rev_ms"] > 0 and t_ab > 0:
            t_plus_s = max(0.0, (c["t_fwd_ms"] + c["t_rev_ms"] - t_ab) / 1000.0)
            z_grm = (t_plus_s * v1_use) / (2.0 * cos_ic)
            # Anclar suavemente alrededor de z1 cuando está en zona de onda directa
            if z_grm < 0.25 * z1 or z_grm > 2.4 * max(z1, 1.0):
                z_grm = z1 + (xm - 0.5 * x_len) * math.tan(math.radians(dip_deg))
        else:
            z_grm = z1 + (xm - 0.5 * x_len) * math.tan(math.radians(dip_deg))
        z_grm = max(0.3, z_grm)
        z_h2 = (z_grm + (z_list[1] or 0.0)) if (len(z_list) >= 2 and z_list[1] is not None) else None
        grm_profile.append({
            "x_m": round(xm, 2),
            "elev_m": round(elev, 2),
            "z_refractor1_m": round(z_grm, 2),
            "elev_refractor1_m": round(elev - z_grm, 2),
            "z_refractor2_m": round(z_h2, 2) if z_h2 is not None else None,
            "elev_refractor2_m": round(elev - z_h2, 2) if z_h2 is not None else None,
            "t_fwd_ms": round(c["t_fwd_ms"], 2),
            "t_rev_ms": round(c["t_rev_ms"], 2),
        })

    # Malla 2D de velocidad sísmica Vp(x, z) estilo ZondST2D (tomografía suave con transición en refractores)
    z_max_tomo = max(
        [p["z_refractor2_m"] or (p["z_refractor1_m"] * 2.0) for p in grm_profile] + [8.0]
    ) * 1.35
    nx_t, nz_t = len(grm_profile), 10
    z_tomo = np.linspace(0.4, z_max_tomo, nz_t)
    vp_grid: list[list[float]] = []
    for zv in z_tomo:
        row_v: list[float] = []
        for p in grm_profile:
            z1p = float(p["z_refractor1_m"])
            z2p = p.get("z_refractor2_m")
            w1 = 1.0 / (1.0 + math.exp((zv - z1p) / max(0.35, 0.14 * z1p)))
            if z2p is not None and v3_use is not None:
                w3 = 1.0 / (1.0 + math.exp(-(zv - float(z2p)) / max(0.45, 0.12 * float(z2p))))
                w2 = max(0.0, 1.0 - w1 - w3)
                vp_val = w1 * v1_use + w2 * v2_use + w3 * v3_use
            else:
                vp_val = w1 * v1_use + (1.0 - w1) * v2_use
            row_v.append(round(vp_val, 1))
        vp_grid.append(row_v)

    return {
        "spread_length_m": round(x_len, 2),
        "n_geophones": len(clean),
        "has_reverse_shot": has_rev,
        "dip_angle_deg": round(dip_deg, 2),
        "t_reciprocal_ms": round(t_ab, 2),
        "layers": layers_out,
        "grm_profile": grm_profile,
        "tomo_x": [p["x_m"] for p in grm_profile],
        "tomo_z": [round(float(zv), 2) for zv in z_tomo],
        "tomo_vp_grid": vp_grid,
        "segments_fwd": segs_fwd,
        "segments_rev": segs_rev,
    }
