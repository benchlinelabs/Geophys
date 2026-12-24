"""Servidor FastAPI de Benchline Geophys (SEV 1D, ERT 2D, Refracción Sísmica GRM, MASW Vs30, .GLOGS, PDF/XLSX/DXF)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from geophys import __version__
from geophys.config import DEFAULT_DB_PATH, STATIC_DIR
from geophys.db.database import GeophysDatabase, preset_campaigns
from geophys.engine.ert import solve_ert
from geophys.engine.masw import solve_masw
from geophys.engine.refraction import solve_refraction
from geophys.engine.sev import forward_schlumberger, solve_sev
from geophys.exports.reports import (
    build_geophys_dxf,
    build_geophys_lisp,
    build_geophys_pdf,
    build_geophys_xlsx,
)


def _analyze_campaign(camp: dict[str, Any]) -> dict[str, Any]:
    sev_in = camp.get("sev") or {}
    ert_in = camp.get("ert") or {}
    ref_in = camp.get("refraction") or {}
    masw_in = camp.get("masw") or {}

    sev_res = solve_sev(
        sev_in.get("readings") or [],
        array_type=sev_in.get("array_type", "schlumberger"),
        n_layers=int(sev_in.get("n_layers", 3)),
        inversion_mode=sev_in.get("inversion_mode", "block"),
    )
    ert_res = solve_ert(
        ert_in.get("points") or [],
        array_type=ert_in.get("array_type", "wenner"),
        electrode_spacing_m=float(ert_in.get("electrode_spacing_m", 5.0)),
        damping_lambda=float(ert_in.get("damping_lambda", 0.18)),
        inversion_mode=ert_in.get("inversion_mode", "smooth_l2"),
        n_iterations=int(ert_in.get("n_iterations", 5)),
    )
    ref_res = solve_refraction(
        ref_in.get("geophones") or [],
        n_layers=int(ref_in.get("n_layers", 3)),
        poisson_nu=float(ref_in.get("poisson_nu", 0.30)),
    )
    masw_res = solve_masw(
        masw_in.get("dispersion") or [],
        layers_input=masw_in.get("layers"),
        aa=float(camp.get("aa", 0.15)),
        av=float(camp.get("av", 0.20)),
        n_layers=int(masw_in.get("n_layers", 5)),
        wavelength_factor=float(masw_in.get("wavelength_factor", 2.4)),
    )
    return {
        "campaign_id": camp.get("id"),
        "sev": sev_res,
        "ert": ert_res,
        "refraction": ref_res,
        "masw": masw_res,
    }


def create_app(db_path: Path | None = None) -> FastAPI:
    app = FastAPI(title="Benchline Geophys API", version=__version__)
    db = GeophysDatabase(db_path or DEFAULT_DB_PATH)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index():
        idx = STATIC_DIR / "index.html"
        return FileResponse(idx) if idx.exists() else {"app": "Geophys", "version": __version__}

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "app": "Geophys",
            "version": __version__,
            "campaigns_count": len(db.list_campaigns()),
            "report_templates": ["informe_geofisico", "ficha_vs30_nsr10", "resumen_ejecutivo"],
        }

    @app.get("/api/benchmarks/verify")
    def verify_benchmarks():
        # 1. SEV 1D 3-layer H-type exact forward -> inversion recovery
        ab2 = np.array([1.5, 2.0, 3.0, 5.0, 8.0, 12.0, 20.0, 35.0, 60.0, 100.0])
        syn = forward_schlumberger(ab2, [120.0, 18.0, 450.0], [2.5, 10.0])
        sev_r = solve_sev([{"ab2_m": float(a), "rho_app": float(v)} for a, v in zip(ab2, syn)], "schlumberger", 3)
        sev_ok = sev_r.get("rms_pct", 99.0) < 2.0 and sev_r.get("curve_type") == "H"

        # 2. Refracción 2 capas exactas (V1=500, V2=2000, z1=5.0 m -> ti2 = 19.365 ms)
        v1, v2, z1 = 500.0, 2000.0, 5.0
        ti2 = (2.0 * z1 * math.sqrt(v2 ** 2 - v1 ** 2)) / (v1 * v2) * 1000.0
        geos = [
            {"x_m": x, "t_fwd_ms": min(1000.0 * x / v1, ti2 + 1000.0 * x / v2) if x > 0 else 0.0,
             "t_rev_ms": min(1000.0 * (60 - x) / v1, ti2 + 1000.0 * (60 - x) / v2) if x < 60 else 0.0}
            for x in [0, 4, 8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60]
        ]
        ref_r = solve_refraction(geos, n_layers=2)
        z_calc = ref_r["layers"][0]["thickness_m"] if ref_r.get("layers") else 0.0
        ref_ok = abs(z_calc - 5.0) < 0.25 and abs(ref_r["layers"][1]["vp_m_s"] - 2000.0) < 40.0

        # 3. MASW Vs30 exact harmonic mean: 10m@150 + 20m@450 -> Vs30 = 30/(10/150 + 20/450) = 270.0 m/s (NSR-10 D)
        masw_r = solve_masw([], layers_input=[{"thickness_m": 10.0, "vs_m_s": 150.0}, {"thickness_m": 20.0, "vs_m_s": 450.0}], aa=0.15, av=0.20)
        masw_ok = abs(masw_r["vs30_m_s"] - 270.0) < 0.5 and masw_r["nsr10"]["site_class_nsr10"] == "D"

        # 4. ERT 2D regularized smoothness inversion RMS < 10%
        p0 = preset_campaigns()["bogota_intercambiador"]
        ert_r = solve_ert(p0["ert"]["points"], "wenner", 5.0, 0.16)
        ert_ok = ert_r.get("rms_pct", 99.0) < 12.0 and ert_r.get("rho_max", 0.0) > 150.0

        checks = [
            {
                "id": "ASTM-G57-SEV-H",
                "case": "Inversión SEV 1D Schlumberger 3 capas Tipo H (O'Neill 1975)",
                "ref": "Tipo H · RMS < 2.0%",
                "calc": f"Tipo {sev_r.get('curve_type')} · RMS = {sev_r.get('rms_pct')}%",
                "pass": bool(sev_ok),
            },
            {
                "id": "ASTM-D5777-REF",
                "case": "Refracción Sísmica Tiempo de Intercepto (V1=500, V2=2000, z1=5.0 m)",
                "ref": "z1 = 5.00 m · V2 = 2000 m/s",
                "calc": f"z1 = {z_calc:.2f} m · V2 = {ref_r['layers'][1]['vp_m_s']:.0f} m/s",
                "pass": bool(ref_ok),
            },
            {
                "id": "NSR10-A24-VS30",
                "case": "Media armónica Vs30 (10m@150 + 20m@450) y Perfil NSR-10 A.2.4",
                "ref": "Vs30 = 270.0 m/s · Perfil D (Fa=1.50)",
                "calc": f"Vs30 = {masw_r['vs30_m_s']:.1f} m/s · Perfil {masw_r['nsr10']['site_class_nsr10']} (Fa={masw_r['nsr10']['fa']:.2f})",
                "pass": bool(masw_ok),
            },
            {
                "id": "ASTM-D6431-ERT2D",
                "case": "Tomografía Eléctrica ERT 2D (Inversión suave L2 Wenner)",
                "ref": "RMS < 12% · Contraste resistivo",
                "calc": f"RMS = {ert_r.get('rms_pct')}% · [{ert_r.get('rho_min')}-{ert_r.get('rho_max')} Ω·m]",
                "pass": bool(ert_ok),
            },
        ]
        return {"benchmarks": checks, "all_passed": all(c["pass"] for c in checks)}

    @app.get("/api/campaigns")
    def list_campaigns():
        return {"campaigns": db.list_campaigns()}

    @app.get("/api/campaigns/{cid}")
    def get_campaign(cid: int):
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        return {"campaign": c, "analysis": _analyze_campaign(c)}

    @app.post("/api/campaigns")
    def create_campaign(payload: dict[str, Any]):
        cid = db.create_campaign(payload)
        c = db.get_campaign(cid)
        return {"id": cid, "campaign": c, "analysis": _analyze_campaign(c)}

    @app.post("/api/campaigns/preset/{preset_key}")
    def create_from_preset(preset_key: str):
        presets = preset_campaigns()
        if preset_key not in presets:
            raise HTTPException(404, f"Preset no existe: {preset_key}")
        cid = db.create_campaign(presets[preset_key])
        c = db.get_campaign(cid)
        return {"id": cid, "campaign": c, "analysis": _analyze_campaign(c)}

    @app.put("/api/campaigns/{cid}")
    def update_campaign(cid: int, payload: dict[str, Any]):
        if not db.update_campaign(cid, payload):
            raise HTTPException(404, "Campaña no encontrada")
        c = db.get_campaign(cid)
        return {"campaign": c, "analysis": _analyze_campaign(c)}

    @app.post("/api/campaigns/{cid}/analyze")
    def analyze_campaign(cid: int, payload: dict[str, Any] | None = None):
        if payload:
            db.update_campaign(cid, payload)
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        return {"campaign": c, "analysis": _analyze_campaign(c)}

    @app.delete("/api/campaigns/{cid}")
    def delete_campaign(cid: int):
        if not db.delete_campaign(cid):
            raise HTTPException(404, "Campaña no encontrada")
        return {"deleted": cid}

    @app.post("/api/campaigns/{cid}/import-glogs")
    async def import_glogs(cid: int, file: UploadFile = File(...)):
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        raw = await file.read()
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(400, f"Archivo .glogs inválido: {exc}") from exc

        bhs_in = data.get("boreholes") or (data.get("project") or {}).get("boreholes") or []
        if not bhs_in:
            raise HTTPException(400, "El archivo .glogs no contiene sondeos.")
        parsed = []
        ert_pts = (c.get("ert") or {}).get("points") or []
        x_span = max((float(p.get("x_m", 0)) for p in ert_pts), default=100.0)
        for i, b in enumerate(bhs_in):
            x_pos = float(b.get("x_m") or ((i + 1) * x_span / (len(bhs_in) + 1)))
            wls = b.get("water_levels") or []
            wl_m = float(wls[0].get("depth_m", 0)) if wls else None
            parsed.append({
                "name": b.get("name", f"P-{i+1:02d}"),
                "x_m": round(x_pos, 1),
                "depth_total_m": float(b.get("depth_total_m", 15.0)),
                "water_level_m": wl_m,
                "strata": b.get("strata") or [],
            })
        db.update_campaign(cid, {"boreholes": parsed})
        updated = db.get_campaign(cid)
        return {"imported_count": len(parsed), "campaign": updated, "analysis": _analyze_campaign(updated)}

    @app.get("/api/campaigns/{cid}/export/pdf")
    def export_pdf(cid: int, template: str | None = Query(default=None), inline: int = Query(default=0)):
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        an = _analyze_campaign(c)
        pdf_bytes = build_geophys_pdf(c, an, template=template)
        disp = "inline" if inline else "attachment"
        tpl_name = (template or (c.get("report_config") or {}).get("template_style") or "informe_geofisico").lower()
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'{disp}; filename="Geophys_{cid}_{tpl_name}.pdf"'},
        )

    @app.get("/api/campaigns/{cid}/export/xlsx")
    def export_xlsx(cid: int):
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        an = _analyze_campaign(c)
        xls_bytes = build_geophys_xlsx(c, an)
        return Response(
            content=xls_bytes,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="Geophys_{cid}_Calculos.xlsx"'},
        )

    @app.get("/api/campaigns/{cid}/export/dxf")
    def export_dxf(cid: int):
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        an = _analyze_campaign(c)
        dxf_txt = build_geophys_dxf(c, an)
        return Response(
            content=dxf_txt.encode("ascii", errors="replace"),
            media_type="application/dxf",
            headers={"Content-Disposition": f'attachment; filename="Geophys_{cid}_Perfil.dxf"'},
        )

    @app.get("/api/campaigns/{cid}/export/lisp")
    def export_lisp(cid: int):
        c = db.get_campaign(cid)
        if not c:
            raise HTTPException(404, "Campaña no encontrada")
        an = _analyze_campaign(c)
        lsp_txt = build_geophys_lisp(c, an)
        return Response(
            content=lsp_txt.encode("latin-1", errors="replace"),
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="GEOPHYSDRAW_{cid}.lsp"'},
        )

    return app
