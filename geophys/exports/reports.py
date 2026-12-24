"""Exportación corporativa de Benchline Geophys:
- 3 plantillas PDF (Informe Geofísico Integral 240 DPI, Ficha Oficial Vs30 NSR-10 A.2.4, Resumen Ejecutivo)
- Excel (.xlsx) de 5 hojas con fórmulas vivas (=30/SUM(...) para Vs30)
- AutoCAD DXF AC1009 + rutina AutoLISP GEOPHYSDRAW.lsp por capas GEOP-*."""

from __future__ import annotations

import base64
import io
import math
from datetime import datetime
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
import numpy as np
from fpdf import FPDF, XPos, YPos
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from geophys import __version__


def _s(text: Any) -> str:
    txt = str(text or "")
    for a, b in [
        ("—", "-"), ("–", "-"), ("·", "|"), ("≥", ">="), ("≤", "<="), ("°", " deg"),
        ("Ω", "Ohm"), ("ρ", "rho"), ("λ", "lam"), ("σ", "sigma"), ("ν", "nu"), ("α", "alpha"),
        ("²", "2"), ("³", "3"), ("×", "x"), ("±", "+/-"), ("→", "->"),
    ]:
        txt = txt.replace(a, b)
    return txt.encode("latin-1", errors="replace").decode("latin-1")


def _b64_to_bytes(data_uri: str | None) -> bytes | None:
    if not data_uri:
        return None
    raw = data_uri.split(",", 1)[1] if "," in data_uri else data_uri
    try:
        return base64.b64decode(raw)
    except Exception:
        return None


def _fig_sev(sev_res: dict[str, Any]) -> bytes:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.0), dpi=220, gridspec_kw={"width_ratios": [1.55, 1.0]})
    curve = sev_res.get("curve") or []
    if curve:
        ab2 = [c["ab2_m"] for c in curve]
        robs = [c["rho_obs"] for c in curve]
        rcalc = [c["rho_calc"] for c in curve]
        ax1.loglog(ab2, robs, "o", color="#1e3a5f", markersize=4.5, label="Campo (obs.)")
        ax1.loglog(ab2, rcalc, "-", color="#6d28d9", linewidth=1.8, label=f"Modelo 1D (RMS {sev_res.get('rms_pct', 0):.2f}%)")
        ax1.set_xlabel("Semiespaciamiento AB/2 (m)", fontsize=8)
        ax1.set_ylabel("Resistividad aparente (Ohm-m)", fontsize=8)
        ax1.set_title(f"Curva SEV ({sev_res.get('array_type','').upper()} · Tipo {sev_res.get('curve_type','')})", fontsize=8.5, fontweight="bold")
        ax1.grid(True, which="both", linestyle=":", alpha=0.45)
        ax1.legend(fontsize=7.2, frameon=True)
        ax1.tick_params(labelsize=7.2)

    layers = sev_res.get("layers") or []
    if layers:
        xs, ys = [], []
        max_z = max((l["depth_to_m"] or 0.0) for l in layers) * 1.35 + 4.0
        for l in layers:
            z0 = l["depth_from_m"]
            z1 = l["depth_to_m"] if l["depth_to_m"] is not None else max_z
            xs.extend([l["rho_ohm_m"], l["rho_ohm_m"]])
            ys.extend([z0, z1])
        ax2.semilogx(xs, ys, color="#0f766e", linewidth=2.2)
        ax2.invert_yaxis()
        ax2.xaxis.set_major_locator(LogLocator(base=10.0, subs=(1.0, 2.0, 5.0), numticks=8))
        ax2.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{int(round(v))}" if v >= 1 else f"{v:.1f}"))
        ax2.xaxis.set_minor_formatter(NullFormatter())
        ax2.set_xlabel("Resistividad verdadera (Ohm-m)", fontsize=8)
        ax2.set_ylabel("Profundidad (m)", fontsize=8)
        ax2.set_title("Modelo Geoeléctrico 1D", fontsize=8.5, fontweight="bold")
        ax2.grid(True, which="both", linestyle=":", alpha=0.45)
        ax2.tick_params(labelsize=7.0)

    fig.tight_layout(pad=1.0)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _fig_ert(ert_res: dict[str, Any], boreholes: list[dict[str, Any]] | None = None) -> bytes:
    fig, ax = plt.subplots(figsize=(7.6, 2.75), dpi=220)
    xc = np.array(ert_res.get("x_centers") or [0.0, 10.0], dtype=float)
    zc = np.array(ert_res.get("z_centers") or [1.0, 5.0], dtype=float)
    grid = np.array(ert_res.get("log_rho_grid") or [[1.5, 1.5], [1.5, 1.5]], dtype=float)
    im = ax.pcolormesh(xc, zc, grid, shading="auto", cmap="turbo")
    ax.invert_yaxis()
    cbar = fig.colorbar(im, ax=ax, pad=0.02, aspect=16)
    cbar.set_label("log10(Resistividad Ohm-m)", fontsize=7.5)
    cbar.ax.tick_params(labelsize=7)

    # Horizonte resistivo estimado
    bp = ert_res.get("bedrock_profile") or []
    if bp:
        ax.plot([b["x_m"] for b in bp], [b["z_m"] for b in bp], "--", color="#111827", linewidth=1.2, label="Horizonte >220 Ohm-m")

    # Superposición de sondeos .glogs si existen
    for bh in boreholes or []:
        bx = float(bh.get("x_m", 0.0))
        if xc.min() <= bx <= xc.max():
            bdepth = min(float(bh.get("depth_total_m", 15.0)), float(zc.max()))
            ax.plot([bx, bx], [0.0, bdepth], color="#ffffff", linewidth=2.4)
            ax.plot([bx, bx], [0.0, bdepth], color="#0f172a", linewidth=1.1)
            ax.text(bx, 0.7, str(bh.get("name", "P")), ha="center", va="top", fontsize=6.8, fontweight="bold",
                    bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "#0f172a", "lw": 0.6})

    ax.set_xlabel("Distancia a lo largo del perfil (m)", fontsize=8)
    ax.set_ylabel("Profundidad (m)", fontsize=8)
    ax.set_title(f"Tomografía Eléctrica 2D (ERT {ert_res.get('array_type','').upper()} · RMS {ert_res.get('rms_pct',0):.2f}%)", fontsize=8.5, fontweight="bold")
    ax.tick_params(labelsize=7.2)
    fig.tight_layout(pad=0.9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _fig_refraction(ref_res: dict[str, Any]) -> bytes:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 2.85), dpi=220)
    prof = ref_res.get("grm_profile") or []
    if prof:
        xs = [p["x_m"] for p in prof]
        tf = [p["t_fwd_ms"] for p in prof]
        tr = [p["t_rev_ms"] for p in prof]
        ax1.plot(xs, tf, "o-", color="#1d4ed8", markersize=3.5, linewidth=1.5, label="Disparo Directo")
        if any(v > 0 for v in tr):
            ax1.plot(xs, tr, "s-", color="#b45309", markersize=3.5, linewidth=1.5, label="Disparo Reverso")
        ax1.set_xlabel("Distancia geófono x (m)", fontsize=8)
        ax1.set_ylabel("Tiempo de arribo t (ms)", fontsize=8)
        ax1.set_title("Dromocronas (ASTM D5777)", fontsize=8.5, fontweight="bold")
        ax1.grid(True, linestyle=":", alpha=0.5)
        ax1.legend(fontsize=7)
        ax1.tick_params(labelsize=7.2)

        z1 = [p["z_refractor1_m"] for p in prof]
        z2 = [p["z_refractor2_m"] for p in prof if p.get("z_refractor2_m") is not None]
        z_bot = max(z2) * 1.35 if z2 else max(z1) * 1.8 + 2.0
        ax2.fill_between(xs, 0, z1, color="#e9d8a6", alpha=0.85, label="Capa 1 (V1)")
        if len(z2) == len(xs):
            ax2.fill_between(xs, z1, z2, color="#94d2bd", alpha=0.85, label="Capa 2 (V2)")
            ax2.fill_between(xs, z2, z_bot, color="#64748b", alpha=0.85, label="Capa 3 (V3)")
        else:
            ax2.fill_between(xs, z1, z_bot, color="#64748b", alpha=0.85, label="Refractor (V2)")
        ax2.invert_yaxis()
        ax2.set_xlabel("Distancia x (m)", fontsize=8)
        ax2.set_ylabel("Profundidad (m)", fontsize=8)
        ax2.set_title("Perfil Sísmico 2D (GRM / Plus-Minus)", fontsize=8.5, fontweight="bold")
        ax2.legend(fontsize=6.8, loc="lower right")
        ax2.tick_params(labelsize=7.2)

    fig.tight_layout(pad=0.9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _fig_masw(masw_res: dict[str, Any]) -> bytes:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 2.95), dpi=220)
    disp = masw_res.get("dispersion") or []
    if disp:
        fs = [d["freq_hz"] for d in disp]
        vobs = [d["vr_m_s"] for d in disp]
        vcalc = [d.get("vr_calc_m_s", d["vr_m_s"]) for d in disp]
        ax1.plot(fs, vobs, "o", color="#0f766e", markersize=4.5, label="Curva Rayleigh obs.")
        ax1.plot(fs, vcalc, "-", color="#6d28d9", linewidth=1.7, label=f"Ajuste (RMS {masw_res.get('rms_disp_pct',0):.1f}%)")
        ax1.set_xlabel("Frecuencia f (Hz)", fontsize=8)
        ax1.set_ylabel("Velocidad de fase Vr (m/s)", fontsize=8)
        ax1.set_title("Curva de Dispersión MASW", fontsize=8.5, fontweight="bold")
        ax1.grid(True, linestyle=":", alpha=0.5)
        ax1.legend(fontsize=7)
        ax1.tick_params(labelsize=7.2)

    layers = masw_res.get("layers") or []
    if layers:
        xs, ys = [], []
        for l in layers:
            xs.extend([l["vs_m_s"], l["vs_m_s"]])
            ys.extend([l["depth_from_m"], l["depth_to_m"]])
        ax2.plot(xs, ys, color="#143452", linewidth=2.3, label="Vs(z)")
        vs30 = float(masw_res.get("vs30_m_s", 0.0))
        ax2.axvline(vs30, color="#c85a17", linestyle="--", linewidth=1.4, label=f"Vs30 = {vs30:.1f} m/s")
        ax2.axhline(30.0, color="#94a3b8", linestyle=":", linewidth=1.0)
        ax2.invert_yaxis()
        ax2.set_xlabel("Velocidad onda de corte Vs (m/s)", fontsize=8)
        ax2.set_ylabel("Profundidad (m)", fontsize=8)
        nsr_cls = (masw_res.get("nsr10") or {}).get("site_class_nsr10", "-")
        ax2.set_title(f"Perfil Vs(z) · NSR-10 Perfil Tipo {nsr_cls}", fontsize=8.5, fontweight="bold")
        ax2.grid(True, linestyle=":", alpha=0.5)
        ax2.legend(fontsize=7)
        ax2.tick_params(labelsize=7.2)

    fig.tight_layout(pad=0.9)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=220)
    plt.close(fig)
    return buf.getvalue()


def _draw_header(pdf: FPDF, title: str, camp: dict[str, Any], cfg: dict[str, Any], accent: tuple[int, int, int]) -> None:
    y0 = 10.0
    w = pdf.w - 24.0
    pdf.set_draw_color(30, 41, 59)
    pdf.set_line_width(0.35)
    pdf.rect(12.0, y0, w, 20.0)
    # Logo empresa (izq)
    pdf.line(44.0, y0, 44.0, y0 + 20.0)
    pdf.line(12.0 + w - 34.0, y0, 12.0 + w - 34.0, y0 + 20.0)
    logo_c = _b64_to_bytes(cfg.get("logo_company_b64"))
    if logo_c:
        pdf.image(io.BytesIO(logo_c), x=14.0, y=y0 + 2.0, w=28.0, h=16.0)
    else:
        pdf.set_xy(13.0, y0 + 5.5)
        pdf.set_font("Helvetica", "B", 6.8)
        pdf.set_text_color(*accent)
        pdf.multi_cell(30.0, 3.4, _s(cfg.get("company_name", "BENCHLINE GEOFISICA")[:36]), align="C")

    # Título central
    pdf.set_fill_color(*accent)
    pdf.rect(44.0, y0, w - 66.0, 6.2, "F")
    pdf.set_xy(45.0, y0 + 1.1)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(w - 68.0, 4.2, _s(title), align="C")

    pdf.set_text_color(15, 23, 42)
    pdf.set_xy(45.5, y0 + 7.2)
    pdf.set_font("Helvetica", "B", 7.6)
    pdf.cell(w - 69.0, 4.0, _s(f"Proyecto: {camp.get('name', '')}"[:74]), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 7.1)
    pdf.cell(w - 69.0, 3.8, _s(f"Cliente: {cfg.get('client_name') or camp.get('client','')} | Ubicacion: {cfg.get('location') or camp.get('location','')}"[:86]), new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.cell(w - 69.0, 3.8, _s(f"Codigo: {cfg.get('project_code','')} | Contrato: {cfg.get('contract_ref','')} | CRS: {camp.get('crs','EPSG:9377')} | Fecha: {datetime.now().strftime('%Y-%m-%d')}"[:92]))

    # Logo cliente o revisión (der)
    logo_cl = _b64_to_bytes(cfg.get("logo_client_b64"))
    if logo_cl:
        pdf.image(io.BytesIO(logo_cl), x=12.0 + w - 32.0, y=y0 + 2.0, w=30.0, h=16.0)
    else:
        pdf.set_xy(12.0 + w - 33.0, y0 + 5.0)
        pdf.set_font("Helvetica", "B", 8.0)
        pdf.set_text_color(*accent)
        pdf.cell(32.0, 4.2, _s(cfg.get("revision", "Rev. 0")), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 6.8)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(32.0, 3.8, _s(f"Geophys v{__version__}"), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.cell(32.0, 3.8, f"Pag. {pdf.page_no()}", align="C")

    pdf.set_text_color(15, 23, 42)
    pdf.set_y(y0 + 23.0)


def _draw_signatures(pdf: FPDF, cfg: dict[str, Any], y_pos: float | None = None) -> None:
    y = y_pos if y_pos is not None else min(pdf.h - 28.0, max(pdf.get_y() + 4.0, pdf.h - 30.0))
    w = pdf.w - 24.0
    col_w = w / 3.0
    roles = [
        ("ELABORO / GEOFISICO", cfg.get("geophysicist_name") or cfg.get("operator_name") or "-", cfg.get("sig_operator_b64")),
        ("REVISO", cfg.get("reviewer_name") or "-", cfg.get("sig_reviewer_b64")),
        ("APROBO", cfg.get("approver_name") or "-", cfg.get("sig_approver_b64")),
    ]
    pdf.set_draw_color(148, 163, 184)
    pdf.set_line_width(0.25)
    for i, (role, name, sig_b64) in enumerate(roles):
        x = 12.0 + i * col_w
        pdf.rect(x, y, col_w, 18.0)
        sig_bytes = _b64_to_bytes(sig_b64)
        if sig_bytes:
            pdf.image(io.BytesIO(sig_bytes), x=x + 8.0, y=y + 1.5, w=col_w - 16.0, h=9.0)
        pdf.set_xy(x + 1.5, y + 10.8)
        pdf.set_font("Helvetica", "B", 6.6)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(col_w - 3.0, 3.2, _s(role), align="C", new_x=XPos.LEFT, new_y=YPos.NEXT)
        pdf.set_font("Helvetica", "", 7.2)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(col_w - 3.0, 3.4, _s(name[:34]), align="C")


def _table(pdf: FPDF, headers: list[str], rows: list[list[str]], widths: list[float], accent: tuple[int, int, int]) -> None:
    pdf.set_fill_color(*accent)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 7.0)
    for h, w in zip(headers, widths):
        pdf.cell(w, 5.2, _s(h), border=1, fill=True, align="C")
    pdf.ln()
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 6.9)
    for idx, row in enumerate(rows):
        pdf.set_fill_color(248, 250, 252) if idx % 2 == 1 else pdf.set_fill_color(255, 255, 255)
        for val, w in zip(row, widths):
            pdf.cell(w, 4.7, _s(val), border=1, fill=True, align="C")
        pdf.ln()


def build_geophys_pdf(camp: dict[str, Any], analysis: dict[str, Any], template: str | None = None) -> bytes:
    cfg = camp.get("report_config") or {}
    tpl = (template or cfg.get("template_style") or "informe_geofisico").strip().lower()
    accent = (109, 40, 217) if tpl == "informe_geofisico" else ((15, 118, 110) if tpl == "ficha_vs30_nsr10" else (20, 52, 82))

    pdf = FPDF(orientation="P", unit="mm", format="Letter")
    pdf.set_auto_page_break(auto=False)
    pdf.set_margins(12.0, 10.0, 12.0)

    masw_r = analysis.get("masw") or {}
    sev_r = analysis.get("sev") or {}
    ert_r = analysis.get("ert") or {}
    ref_r = analysis.get("refraction") or {}
    nsr = masw_r.get("nsr10") or {}

    if tpl == "ficha_vs30_nsr10":
        pdf.add_page()
        _draw_header(pdf, "CERTIFICADO DE PERFIL SISMICO Vs30 — NSR-10 TITULO A.2.4 / ASCE 7-22", camp, cfg, accent)
        # KPIs principales en banda superior
        kpis = [
            ("Vs30 PONDERADO", f"{masw_r.get('vs30_m_s', 0):.1f} m/s"),
            ("PERFIL NSR-10", f"Tipo {nsr.get('site_class_nsr10', '-')}"),
            ("FACTORES Fa / Fv", f"{nsr.get('fa', 1.0):.2f} / {nsr.get('fv', 1.0):.2f}"),
            ("PERIODO T0 (30 m)", f"{masw_r.get('t0_s', 0):.3f} s"),
        ]
        kw = (pdf.w - 24.0) / 4.0
        yk = pdf.get_y()
        for i, (lbl, val) in enumerate(kpis):
            xk = 12.0 + i * kw
            pdf.set_fill_color(244, 248, 247)
            pdf.set_draw_color(*accent)
            pdf.rect(xk, yk, kw - 1.5, 13.5, "DF")
            pdf.set_xy(xk + 2.0, yk + 1.8)
            pdf.set_font("Helvetica", "B", 6.5)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(kw - 5.5, 3.5, _s(lbl), new_x=XPos.LEFT, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", "B", 11.0)
            pdf.set_text_color(*accent)
            pdf.cell(kw - 5.5, 6.5, _s(val))
        pdf.set_text_color(15, 23, 42)
        pdf.set_y(yk + 16.5)

        pdf.set_font("Helvetica", "", 7.8)
        pdf.multi_cell(pdf.w - 24.0, 4.3, _s(
            f"Clasificacion normativa: {nsr.get('description', '')} | Eurocode 8: {nsr.get('site_class_ec8', '')} | "
            f"Aceleracion Aa = {nsr.get('aa', 0.15):.2f}g, Av = {nsr.get('av', 0.20):.2f}g | "
            f"Alerta potencial de licuacion (<200 m/s en 15 m): {'SI - Revisar estudio detallado' if masw_r.get('liquefaction_alert') else 'NO'}. "
            f"Equipo: {cfg.get('equipment_seismic', '')}."
        ))
        pdf.ln(2.0)

        fig_m = _fig_masw(masw_r)
        pdf.image(io.BytesIO(fig_m), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
        pdf.set_y(pdf.get_y() + 76.0)

        pdf.set_font("Helvetica", "B", 8.2)
        pdf.set_text_color(*accent)
        pdf.cell(0, 5.0, "TABLA DE CALCULO ARMONICO Vs30 = 30 / Suma(d_i / Vs_i)", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        rows_m = [
            [
                str(l["layer"]), f"{l['depth_from_m']:.1f} - {l['depth_to_m']:.1f}",
                f"{l['d_in_30m']:.2f}", f"{l['vs_m_s']:.1f}", f"{l['travel_time_s']:.5f}",
                f"{l['density_kg_m3']:.0f}", f"{l['gmax_mpa']:.1f}",
            ]
            for l in (masw_r.get("layers") or [])
        ]
        _table(pdf, ["Capa", "Prof. (m)", "d en 30m (m)", "Vs (m/s)", "d/Vs (s)", "Dens. (kg/m3)", "Gmax (MPa)"],
               rows_m, [16, 30, 26, 26, 28, 32, 33.6], accent)

        pdf.ln(3.0)
        pdf.set_font("Helvetica", "", 7.3)
        pdf.multi_cell(pdf.w - 24.0, 4.0, _s(cfg.get("notes", "")))
        _draw_signatures(pdf, cfg, y_pos=pdf.h - 26.0)
        return bytes(pdf.output())

    # PLANTILLA COMPLETA (2 páginas) o RESUMEN EJECUTIVO (1 página)
    pdf.add_page()
    head_title = "INFORME TECNICO INTEGRAL DE GEOFISICA APLICADA" if tpl == "informe_geofisico" else "RESUMEN EJECUTIVO DE EXPLORACION GEOFISICA"
    _draw_header(pdf, head_title, camp, cfg, accent)

    # Sección 1: SEV 1D + ERT 2D
    pdf.set_font("Helvetica", "B", 8.4)
    pdf.set_text_color(*accent)
    dz = sev_r.get("dar_zarrouk") or {}
    pdf.cell(0, 5.0, _s(f"1. SONDEO ELECTRICO VERTICAL (SEV 1D) — RMS {sev_r.get('rms_pct', 0):.2f}% | S = {dz.get('total_S_siemens', 0):.3f} S | T = {dz.get('total_T_ohm_m2', 0):.0f} Ohm-m2"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.image(io.BytesIO(_fig_sev(sev_r)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
    pdf.set_y(pdf.get_y() + 74.5)

    sev_rows = [
        [
            str(l["layer"]),
            f"{l['depth_from_m']:.1f} - {l['depth_to_m']:.1f}" if l["depth_to_m"] is not None else f"> {l['depth_from_m']:.1f}",
            f"{l['thickness_m']:.2f}" if l["thickness_m"] is not None else "Infinito",
            f"{l['rho_ohm_m']:.1f}",
            l["lithology"][:44],
            l["hydro"][:42],
        ]
        for l in (sev_r.get("layers") or [])
    ]
    _table(pdf, ["Capa", "Prof. (m)", "Esp. (m)", "Rho (Ohm-m)", "Interpretacion Litologica", "Potencial Hidrogeologico"],
           sev_rows, [11, 22, 18, 22, 62, 56.6], accent)

    pdf.ln(3.5)
    pdf.set_font("Helvetica", "B", 8.4)
    pdf.set_text_color(*accent)
    pdf.cell(0, 5.0, _s(f"2. TOMOGRAFIA DE RESISTIVIDAD ELECTRICA 2D (ERT) — RMS {ert_r.get('rms_pct', 0):.2f}% | DOI {ert_r.get('doi_max_m', 0):.1f} m"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.image(io.BytesIO(_fig_ert(ert_r, camp.get("boreholes"))), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
    pdf.set_y(pdf.get_y() + 69.0)

    anoms = ert_r.get("anomalies") or []
    pdf.set_font("Helvetica", "", 7.3)
    pdf.set_text_color(15, 23, 42)
    if anoms:
        txt_a = " | ".join(f"{a['type']} (x={a['x_range_m'][0]}-{a['x_range_m'][1]} m, z={a['z_range_m'][0]}-{a['z_range_m'][1]} m)" for a in anoms[:2])
        pdf.multi_cell(pdf.w - 24.0, 3.9, _s(f"Anomalias ERT: {txt_a}"))
    else:
        pdf.cell(0, 4.0, "Sin anomalias extremas fuera del rango estratigrafico normal.")

    if tpl == "resumen_ejecutivo":
        pdf.ln(1.5)
        pdf.set_font("Helvetica", "B", 8.0)
        pdf.set_text_color(*accent)
        pdf.cell(0, 4.8, _s(f"3. SINTESIS SISMICA & Vs30: Perfil NSR-10 Tipo {nsr.get('site_class_nsr10','-')} (Vs30 = {masw_r.get('vs30_m_s',0):.1f} m/s, Fa={nsr.get('fa',1):.2f}, Fv={nsr.get('fv',1):.2f}, T0={masw_r.get('t0_s',0):.3f} s)"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
        return bytes(pdf.output())

    # Página 2: Refracción Sísmica + MASW Vs30 + Firmas
    pdf.add_page()
    _draw_header(pdf, "INFORME TECNICO INTEGRAL DE GEOFISICA APLICADA — SISMICA Y Vs30", camp, cfg, accent)

    pdf.set_font("Helvetica", "B", 8.4)
    pdf.set_text_color(*accent)
    pdf.cell(0, 5.0, _s(f"3. REFRACCION SISMICA (ASTM D5777) — Tendido {ref_r.get('spread_length_m',0):.1f} m | Buzamiento est. {ref_r.get('dip_angle_deg',0):.1f} deg"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.image(io.BytesIO(_fig_refraction(ref_r)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
    pdf.set_y(pdf.get_y() + 71.0)

    ref_rows = [
        [
            str(l["layer"]),
            f"{l['vp_m_s']:.0f}",
            f"{l['depth_from_m']:.1f} - {l['depth_to_m']:.1f}" if l["depth_to_m"] is not None else f"> {l['depth_from_m']:.1f}",
            f"{l['ed_mpa']:.0f}",
            l["cat_tractor"][:34],
            l["excavability"][:46],
        ]
        for l in (ref_r.get("layers") or [])
    ]
    _table(pdf, ["Capa", "Vp (m/s)", "Prof. (m)", "Ed (MPa)", "Equipo CAT Ref.", "Excavabilidad / Rippability"],
           ref_rows, [11, 20, 22, 19, 48, 71.6], accent)

    pdf.ln(3.5)
    pdf.set_font("Helvetica", "B", 8.4)
    pdf.set_text_color(*accent)
    pdf.cell(0, 5.0, _s(f"4. PERFIL MASW / Vs30 (NSR-10 A.2.4) — Vs30 = {masw_r.get('vs30_m_s',0):.1f} m/s | Perfil Tipo {nsr.get('site_class_nsr10','-')} | Fa={nsr.get('fa',1):.2f} | Fv={nsr.get('fv',1):.2f}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.image(io.BytesIO(_fig_masw(masw_r)), x=12.0, y=pdf.get_y(), w=pdf.w - 24.0)
    pdf.set_y(pdf.get_y() + 73.5)

    pdf.set_font("Helvetica", "", 7.3)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(pdf.w - 24.0, 3.8, _s(
        f"Equipos: {cfg.get('equipment_sev_ert','')} | {cfg.get('equipment_seismic','')}. {cfg.get('notes','')}"
    ))
    _draw_signatures(pdf, cfg, y_pos=pdf.h - 25.0)
    return bytes(pdf.output())


def build_geophys_xlsx(camp: dict[str, Any], analysis: dict[str, Any]) -> bytes:
    """Genera libro Excel de 5 hojas con fórmulas vivas de Vs30 y Dar Zarrouk."""
    wb = Workbook()
    h_fill = PatternFill("solid", fgColor="143452")
    h_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    b_font = Font(name="Calibri", size=10, bold=True)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_table(ws, header_row: int, max_row: int, ncols: int) -> None:
        for c in range(1, ncols + 1):
            cell = ws.cell(header_row, c)
            cell.fill = h_fill
            cell.font = h_font
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = border
        for r in range(header_row + 1, max_row + 1):
            for c in range(1, ncols + 1):
                cell = ws.cell(r, c)
                cell.border = border
                cell.alignment = Alignment(horizontal="center" if c <= 5 else "left", vertical="center")
        for c in range(1, ncols + 1):
            ws.column_dimensions[get_column_letter(c)].width = 18

    # 1. Resumen NSR-10
    ws0 = wb.active
    ws0.title = "Resumen_NSR10"
    masw_r = analysis.get("masw") or {}
    nsr = masw_r.get("nsr10") or {}
    sev_r = analysis.get("sev") or {}
    ert_r = analysis.get("ert") or {}
    ref_r = analysis.get("refraction") or {}

    ws0["A1"] = f"BENCHLINE GEOPHYS v{__version__} — RESUMEN INTEGRAL DE CAMPAÑA"
    ws0["A1"].font = Font(name="Calibri", size=13, bold=True, color="143452")
    rows0 = [
        ("Proyecto", camp.get("name", "")),
        ("Ubicación", camp.get("location", "")),
        ("Cliente", camp.get("client", "")),
        ("Vs30 (m/s)", "=MASW_Vs30!E14"),
        ("Perfil de Suelo NSR-10 A.2.4", f"Tipo {nsr.get('site_class_nsr10', '-')}"),
        ("Fa / Fv", f"{nsr.get('fa', 1.0):.3f} / {nsr.get('fv', 1.0):.3f}"),
        ("Periodo Fundamental T0 (s)", masw_r.get("t0_s", 0.0)),
        ("SEV 1D RMS (%)", sev_r.get("rms_pct", 0.0)),
        ("ERT 2D RMS (%) / DOI (m)", f"{ert_r.get('rms_pct', 0.0)}% / {ert_r.get('doi_max_m', 0.0)} m"),
        ("Refracción Sísmica Tendido (m)", ref_r.get("spread_length_m", 0.0)),
    ]
    for i, (k, v) in enumerate(rows0, start=3):
        ws0.cell(i, 1, k).font = b_font
        ws0.cell(i, 2, v)
    ws0.column_dimensions["A"].width = 32
    ws0.column_dimensions["B"].width = 48

    # 2. SEV 1D
    ws1 = wb.create_sheet("SEV_1D")
    ws1.append(["Capa", "Prof. Desde (m)", "Prof. Hasta (m)", "Espesor h (m)", "Resistividad (Ohm-m)", "S = h/rho (S)", "T = h*rho (Ohm-m2)", "Litología Estimada"])
    for idx, l in enumerate(sev_r.get("layers") or [], start=2):
        h_v = l["thickness_m"] if l["thickness_m"] is not None else 0.0
        ws1.append([
            l["layer"], l["depth_from_m"], l["depth_to_m"] if l["depth_to_m"] is not None else "Infinito",
            h_v, l["rho_ohm_m"], f"=IF(D{idx}>0, D{idx}/E{idx}, 0)", f"=IF(D{idx}>0, D{idx}*E{idx}, 0)", l["lithology"]
        ])
    style_table(ws1, 1, ws1.max_row, 8)

    # 3. ERT 2D
    ws2 = wb.create_sheet("ERT_2D")
    ws2.append(["Perfil X (m)", "Prof. Z (m)", "Resistividad Invertida (Ohm-m)"])
    xc = ert_r.get("x_centers") or []
    zc = ert_r.get("z_centers") or []
    rg = ert_r.get("rho_grid") or []
    for iz, zval in enumerate(zc):
        for ix, xval in enumerate(xc):
            if iz < len(rg) and ix < len(rg[iz]):
                ws2.append([xval, zval, rg[iz][ix]])
    style_table(ws2, 1, min(ws2.max_row, 350), 3)

    # 4. Refracción Sísmica
    ws3 = wb.create_sheet("Refraccion_Sismica")
    ws3.append(["Capa", "Vp (m/s)", "Prof. Desde (m)", "Prof. Hasta (m)", "Ed (MPa)", "Equipo CAT", "Excavabilidad"])
    for l in ref_r.get("layers") or []:
        ws3.append([l["layer"], l["vp_m_s"], l["depth_from_m"], l["depth_to_m"] if l["depth_to_m"] is not None else "Infinito", l["ed_mpa"], l["cat_tractor"], l["excavability"]])
    style_table(ws3, 1, ws3.max_row, 7)

    # 5. MASW Vs30 con fórmula viva =30/SUM(E2:E...)
    ws4 = wb.create_sheet("MASW_Vs30")
    ws4.append(["Capa", "Prof. Desde (m)", "Prof. Hasta (m)", "d en 30 m (m)", "Vs (m/s)", "d / Vs (s)", "Gmax (MPa)"])
    m_layers = masw_r.get("layers") or []
    for idx, l in enumerate(m_layers, start=2):
        ws4.append([l["layer"], l["depth_from_m"], l["depth_to_m"], l["d_in_30m"], l["vs_m_s"], f"=IF(E{idx}>0, D{idx}/E{idx}, 0)", l["gmax_mpa"]])
    last_r = max(2, len(m_layers) + 1)
    ws4.cell(14, 1, "Vs30 Ponderado (NSR-10 A.2.4)").font = b_font
    ws4.cell(14, 5, f"=IF(SUM(F2:F{last_r})>0, 30/SUM(F2:F{last_r}), 0)").font = b_font
    style_table(ws4, 1, last_r, 7)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_geophys_dxf(camp: dict[str, Any], analysis: dict[str, Any]) -> str:
    """Exporta perfil sísmico GRM + horizonte ERT + sondeos superpuestos en DXF R12 (AC1009)."""
    lines = ["0", "SECTION", "2", "ENTITIES"]

    def add_poly(pts: list[tuple[float, float]], layer: str) -> None:
        if len(pts) < 2:
            return
        for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
            lines.extend(["0", "LINE", "8", layer, "10", f"{x1:.3f}", "20", f"{y1:.3f}", "30", "0.0", "11", f"{x2:.3f}", "21", f"{y2:.3f}", "31", "0.0"])

    def add_text(x: float, y: float, txt: str, layer: str, h: float = 0.8) -> None:
        lines.extend(["0", "TEXT", "8", layer, "10", f"{x:.3f}", "20", f"{y:.3f}", "30", "0.0", "40", f"{h:.2f}", "1", _s(txt)])

    prof = (analysis.get("refraction") or {}).get("grm_profile") or []
    if prof:
        add_poly([(p["x_m"], p["elev_m"]) for p in prof], "GEOP-TERRENO")
        add_poly([(p["x_m"], p["elev_refractor1_m"]) for p in prof], "GEOP-REFRACTOR-1")
        p2 = [(p["x_m"], p["elev_refractor2_m"]) for p in prof if p.get("elev_refractor2_m") is not None]
        if p2:
            add_poly(p2, "GEOP-REFRACTOR-2")

    bp = (analysis.get("ert") or {}).get("bedrock_profile") or []
    elev_ref = prof[0]["elev_m"] if prof else 0.0
    if bp:
        add_poly([(b["x_m"], elev_ref - b["z_m"]) for b in bp], "GEOP-ERT-BASAMENTO")

    for bh in camp.get("boreholes") or []:
        bx = float(bh.get("x_m", 0.0))
        bd = float(bh.get("depth_total_m", 15.0))
        add_poly([(bx, elev_ref), (bx, elev_ref - bd)], "GEOP-SONDEOS")
        add_text(bx + 0.4, elev_ref + 0.8, bh.get("name", "P"), "GEOP-TEXTO")

    lines.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(lines) + "\n"


def build_geophys_lisp(camp: dict[str, Any], analysis: dict[str, Any]) -> str:
    """Genera rutina AutoLISP GEOPHYSDRAW para AutoCAD / Civil 3D."""
    prof = (analysis.get("refraction") or {}).get("grm_profile") or []
    out = [
        f"; Benchline Geophys v{__version__} — Rutina AutoLISP GEOPHYSDRAW",
        f"; Proyecto: {_s(camp.get('name', ''))}",
        "(defun c:GEOPHYSDRAW ( / oldos )",
        '  (setq oldos (getvar "OSMODE")) (setvar "OSMODE" 0)',
        '  (command "_.-LAYER" "_M" "GEOP-TERRENO" "_C" "3" "" "_M" "GEOP-REFRACTOR-1" "_C" "5" "" "_M" "GEOP-REFRACTOR-2" "_C" "1" "" "")',
    ]
    if prof:
        pts_t = " ".join(f"'({p['x_m']:.2f} {p['elev_m']:.2f})" for p in prof)
        pts_r1 = " ".join(f"'({p['x_m']:.2f} {p['elev_refractor1_m']:.2f})" for p in prof)
        out.append('  (command "_.-LAYER" "_S" "GEOP-TERRENO" "")')
        out.append(f'  (apply \'command (append \'("_.PLINE") (list {pts_t}) \'("")))')
        out.append('  (command "_.-LAYER" "_S" "GEOP-REFRACTOR-1" "")')
        out.append(f'  (apply \'command (append \'("_.PLINE") (list {pts_r1}) \'("")))')
    out.extend(['  (setvar "OSMODE" oldos)', '  (princ "\\nPerfil geofisico GEOPHYSDRAW dibujado.") (princ)', ")", ""])
    return "\n".join(out)
