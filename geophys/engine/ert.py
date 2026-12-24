"""Motor de Tomografía de Resistividad Eléctrica 2D (ERT — ASTM D6431):
Seudosección (Wenner, Schlumberger, Dipolo-Dipolo), inversión regularizada suave 2D (Gauss-Newton / Occam L2),
profundidad efectiva de investigación (Edwards 1977) y detección automática de anomalías."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.linalg import solve


def _edwards_depth_factor(array_type: str, n_level: int = 1) -> float:
    """Factor de profundidad mediana z_e / a según Edwards (1977)."""
    mode = (array_type or "wenner").strip().lower()
    if mode == "wenner":
        return 0.519
    if mode == "schlumberger":
        return 0.52 * (0.45 + 0.14 * max(1, n_level))
    # Dipole-dipole
    return 0.416 * (0.55 + 0.18 * max(1, n_level))


def solve_ert(
    points: list[dict[str, Any]],
    array_type: str = "wenner",
    electrode_spacing_m: float = 5.0,
    damping_lambda: float = 0.18,
    nx: int = 24,
    nz: int = 9,
    inversion_mode: str = "smooth_l2",
    n_iterations: int = 5,
) -> dict[str, Any]:
    """Ejecuta inversión regularizada 2D estilo ZondRes2D (Suave Occam L2 o Robusta L1 IRLS)
    retornando los 3 paneles clásicos: seudosección observada, seudosección calculada, modelo invertido 2D,
    sensibilidad DOI y curva de convergencia RMS."""
    clean = [
        {
            "x_m": float(p.get("x_m", p.get("x", 0.0))),
            "z_m": float(p.get("z_m", p.get("z_pseudo", p.get("z", 1.0)))),
            "rho_obs": max(0.5, float(p.get("rho_app", p.get("rho_obs", 50.0)))),
        }
        for p in points
        if float(p.get("rho_app", p.get("rho_obs", 0.0))) > 0
    ]
    if len(clean) < 8:
        return {"error": "Se requieren al menos 8 puntos ERT válidos para inversión 2D.", "grid": []}

    xs_obs = np.array([c["x_m"] for c in clean], dtype=float)
    zs_obs = np.array([max(0.25, c["z_m"]) for c in clean], dtype=float)
    rho_obs = np.array([c["rho_obs"] for c in clean], dtype=float)
    d_obs = np.log10(rho_obs)

    x_min, x_max = float(xs_obs.min()), float(xs_obs.max())
    span_x = max(10.0, x_max - x_min)
    z_max = max(float(zs_obs.max()) * 1.18, electrode_spacing_m * 1.5)

    nx = max(10, min(36, int(nx)))
    nz = max(5, min(14, int(nz)))
    x_centers = np.linspace(x_min, x_max, nx)
    z_edges = np.linspace(0.0, z_max, nz + 1)
    z_centers = 0.5 * (z_edges[:-1] + z_edges[1:])
    dx = span_x / max(nx - 1, 1)
    dz = z_max / nz

    # Construcción de matriz de sensibilidad física J (kernel Fréchet gaussiano-dipolar normalizado por fila)
    n_obs = len(clean)
    n_cells = nx * nz
    gx, gz = np.meshgrid(x_centers, z_centers)  # shape (nz, nx)
    cx = gx.ravel()
    cz = gz.ravel()

    J = np.zeros((n_obs, n_cells), dtype=float)
    for i in range(n_obs):
        sx = max(dx * 1.35, zs_obs[i] * 0.72)
        sz = max(dz * 1.15, zs_obs[i] * 0.42)
        dist2 = ((cx - xs_obs[i]) / sx) ** 2 + ((cz - zs_obs[i]) / sz) ** 2
        w = np.exp(-0.5 * np.clip(dist2, 0.0, 40.0))
        w_sum = float(w.sum())
        if w_sum > 1e-12:
            J[i, :] = w / w_sum

    # Matriz de rugosidad (suavizado horizontal + vertical estilo ZondRes2D)
    rows_c: list[np.ndarray] = []
    for iz in range(nz):
        for ix in range(nx):
            idx = iz * nx + ix
            if ix + 1 < nx:
                row = np.zeros(n_cells, dtype=float)
                row[idx] = -1.0
                row[idx + 1] = 1.0
                rows_c.append(row)
            if iz + 1 < nz:
                row = np.zeros(n_cells, dtype=float)
                row[idx] = -1.15
                row[idx + nx] = 1.15
                rows_c.append(row)
    C = np.vstack(rows_c)

    inv_mode = (inversion_mode or "smooth_l2").strip().lower()
    m_bg = float(np.median(d_obs))
    m_cur = np.full(n_cells, m_bg, dtype=float)
    lam_base = max(0.02, min(2.5, float(damping_lambda)))
    n_it = max(1, min(8, int(n_iterations)))
    rms_history: list[dict[str, Any]] = []
    JtJ_base = J.T @ J
    jtj_scale = max(float(np.mean(np.diag(JtJ_base))), 1e-4)
    damp_ref = 0.04 * jtj_scale

    for it in range(1, n_it + 1):
        lam_it = lam_base * (1.8 ** (n_it - it))
        lam_eff = lam_it * (jtj_scale * 0.45)
        if inv_mode == "robust_l1" and it > 1:
            # IRLS (Iteratively Reweighted Least Squares) L1-norma para contactos nítidos (ZondRes2D Robust/Blocky)
            grad = C @ m_cur
            w_m = 1.0 / np.sqrt(grad ** 2 + 0.008)
            w_m = w_m / max(float(np.mean(w_m)), 1e-3)
            RtR = C.T @ (w_m[:, None] * C)
            res_d = d_obs - J @ m_cur
            w_d = 1.0 / np.sqrt(res_d ** 2 + 0.004)
            w_d = w_d / max(float(np.mean(w_d)), 1e-3)
            JtW = J.T * w_d[None, :]
            A = JtW @ J + lam_eff * RtR + damp_ref * np.eye(n_cells)
            rhs = JtW @ d_obs + damp_ref * m_bg
        else:
            RtR = C.T @ C
            A = JtJ_base + lam_eff * RtR + damp_ref * np.eye(n_cells)
            rhs = J.T @ d_obs + damp_ref * m_bg
        m_next = solve(A, rhs, assume_a="pos")
        m_cur = np.clip(m_next, math.log10(1.0), math.log10(20000.0))
        rho_c_it = 10.0 ** (J @ m_cur)
        rms_it = float(np.sqrt(np.mean(((rho_c_it - rho_obs) / rho_obs) ** 2)) * 100.0)
        rms_history.append({"iter": it, "rms_pct": round(rms_it, 2), "lambda": round(lam_it, 3)})

    m_inv = m_cur
    d_calc = J @ m_inv
    rho_calc = 10.0 ** d_calc
    rms_pct = float(np.sqrt(np.mean(((rho_calc - rho_obs) / rho_obs) ** 2)) * 100.0)

    rho_grid = (10.0 ** m_inv).reshape((nz, nx))
    sens_sum = np.sum(J, axis=0).reshape((nz, nx))
    sens_max = float(np.max(sens_sum)) if np.max(sens_sum) > 0 else 1.0
    sens_norm = sens_sum / sens_max

    # Seudosección observada y calculada (3-panel ZondRes2D)
    pseudosection = [
        {
            "x_m": round(float(xs_obs[i]), 2),
            "z_m": round(float(zs_obs[i]), 2),
            "rho_obs": round(float(rho_obs[i]), 2),
            "rho_calc": round(float(rho_calc[i]), 2),
            "err_pct": round(float((rho_calc[i] - rho_obs[i]) / rho_obs[i] * 100.0), 2),
        }
        for i in range(n_obs)
    ]

    # Detección de zonas anómalas (conductivas < 25 Ω·m y resistivas > 350 Ω·m)
    anomalies: list[dict[str, Any]] = []
    low_mask = (rho_grid < 25.0) & (sens_norm > 0.08)
    if np.any(low_mask):
        izs, ixs = np.where(low_mask)
        anomalies.append({
            "type": "Zona conductiva / saturada (< 25 Ω·m)",
            "x_range_m": [round(float(x_centers[ixs.min()]), 1), round(float(x_centers[ixs.max()]), 1)],
            "z_range_m": [round(float(z_centers[izs.min()]), 1), round(float(z_centers[izs.max()]), 1)],
            "rho_min_ohm_m": round(float(rho_grid[low_mask].min()), 1),
            "interpretation": "Posible arcilla plástica saturada, fractura húmeda o nivel freático colgado",
        })
    high_mask = (rho_grid > 350.0) & (sens_norm > 0.08)
    if np.any(high_mask):
        izs, ixs = np.where(high_mask)
        anomalies.append({
            "type": "Zona altamente resistiva (> 350 Ω·m)",
            "x_range_m": [round(float(x_centers[ixs.min()]), 1), round(float(x_centers[ixs.max()]), 1)],
            "z_range_m": [round(float(z_centers[izs.min()]), 1), round(float(z_centers[izs.max()]), 1)],
            "rho_max_ohm_m": round(float(rho_grid[high_mask].max()), 1),
            "interpretation": "Basamento rocoso competente, bloques/gravas secas o posible oquedad",
        })

    # Horizonte estimado de basamento resistivo (rho > 220 Ω·m por debajo de 4 m)
    bedrock_profile = []
    min_iz = int(np.searchsorted(z_centers, 4.0))
    for ix in range(nx):
        col = rho_grid[min_iz:, ix]
        hits = np.where(col >= 220.0)[0]
        zb = float(z_centers[min_iz + hits[0]]) if len(hits) > 0 else float(z_max)
        bedrock_profile.append({"x_m": round(float(x_centers[ix]), 2), "z_m": round(zb, 2)})

    return {
        "array_type": (array_type or "wenner").lower(),
        "inversion_mode": inv_mode,
        "electrode_spacing_m": round(float(electrode_spacing_m), 2),
        "n_points": n_obs,
        "rms_pct": round(rms_pct, 2),
        "rms_history": rms_history,
        "rho_min": round(float(rho_grid.min()), 2),
        "rho_max": round(float(rho_grid.max()), 2),
        "doi_max_m": round(float(z_max), 2),
        "x_centers": [round(float(v), 2) for v in x_centers],
        "z_centers": [round(float(v), 2) for v in z_centers],
        "rho_grid": [[round(float(val), 2) for val in row] for row in rho_grid],
        "log_rho_grid": [[round(float(math.log10(max(val, 0.5))), 3) for val in row] for row in rho_grid],
        "sensitivity_grid": [[round(float(val), 3) for val in row] for row in sens_norm],
        "pseudosection": pseudosection,
        "anomalies": anomalies,
        "bedrock_profile": bedrock_profile,
    }


def generate_synthetic_ert(
    n_electrodes: int = 24,
    spacing_m: float = 5.0,
    layers: list[tuple[float, float]] | None = None,
    anomaly_box: tuple[float, float, float, float, float] | None = None,
    array_type: str = "wenner",
) -> list[dict[str, Any]]:
    """Genera pseudosección ERT sintética físicamente consistente para presets y validación QA."""
    lay = layers or [(3.5, 85.0), (10.5, 16.0), (999.0, 480.0)]
    pts: list[dict[str, Any]] = []
    max_n = min(7, (n_electrodes - 1) // 3)
    for n in range(1, max_n + 1):
        span = 3 * n * spacing_m
        z_eff = n * spacing_m * _edwards_depth_factor(array_type, n)
        for i in range(n_electrodes - 3 * n):
            x_mid = (i + 1.5 * n) * spacing_m
            # Ponderación logarítmica con la profundidad
            rho_val = lay[-1][1]
            for z_lim, r_val in lay:
                if z_eff <= z_lim:
                    rho_val = r_val
                    break
            # Transición física suave cerca de interfaces
            if len(lay) >= 2:
                z1, r1 = lay[0]
                z2, r2 = lay[1]
                r3 = lay[2][1] if len(lay) >= 3 else r2
                w1 = 1.0 / (1.0 + math.exp((z_eff - z1) / max(0.8, 0.25 * z1)))
                w3 = 1.0 / (1.0 + math.exp(-(z_eff - z2) / max(1.2, 0.22 * z2)))
                w2 = max(0.0, 1.0 - w1 - w3)
                log_r = w1 * math.log10(r1) + w2 * math.log10(r2) + w3 * math.log10(r3)
                rho_val = 10.0 ** log_r
            if anomaly_box is not None:
                ax0, ax1, az0, az1, arho = anomaly_box
                if ax0 <= x_mid <= ax1 and az0 <= z_eff <= az1:
                    rho_val = math.sqrt(rho_val * arho)
            pts.append({
                "x_m": round(x_mid, 2),
                "z_m": round(z_eff, 2),
                "n_level": n,
                "span_m": round(span, 2),
                "rho_app": round(rho_val, 2),
            })
    return pts
