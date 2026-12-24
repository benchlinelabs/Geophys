"""Pruebas automatizadas de los motores geofísicos, API FastAPI y exportaciones de Benchline Geophys."""

from __future__ import annotations

import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader

from geophys import __version__
from geophys.api.server import create_app


def test_geophys_benchmarks_and_modes(tmp_path: Path) -> None:
    app = create_app(tmp_path / "geophys_test.db")
    client = TestClient(app)

    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["version"] == __version__

    qa = client.get("/api/benchmarks/verify")
    assert qa.status_code == 200
    body = qa.json()
    assert body["all_passed"] is True, body
    assert len(body["benchmarks"]) == 4


def test_geophys_exports_glogs_and_robust_ert(tmp_path: Path) -> None:
    app = create_app(tmp_path / "geophys_exp.db")
    client = TestClient(app)

    camps = client.get("/api/campaigns").json()["campaigns"]
    cid = camps[0]["id"]
    full = client.get(f"/api/campaigns/{cid}").json()
    camp = full["campaign"]

    # Probar modo Smooth Occam 1D y Robusta L1 IRLS
    camp["sev"]["inversion_mode"] = "smooth"
    camp["ert"]["inversion_mode"] = "robust_l1"
    an = client.post(f"/api/campaigns/{cid}/analyze", json=camp)
    assert an.status_code == 200
    an_d = an.json()["analysis"]
    assert an_d["sev"]["inversion_mode"] == "smooth"
    assert an_d["ert"]["inversion_mode"] == "robust_l1"
    assert len(an_d["ert"]["rms_history"]) >= 4
    assert len(an_d["refraction"]["tomo_vp_grid"]) >= 8

    # Importar .glogs sintético
    glogs_payload = json.dumps({
        "boreholes": [
            {"name": "P-99", "x_m": 45.0, "depth_total_m": 18.0, "water_levels": [{"depth_m": 2.2}], "strata": [{"depth_from_m": 0, "depth_to_m": 10, "uscs": "CH"}]}
        ]
    }).encode("utf-8")
    imp = client.post(f"/api/campaigns/{cid}/import-glogs", files={"file": ("camp.glogs", glogs_payload, "application/json")})
    assert imp.status_code == 200 and imp.json()["imported_count"] == 1

    # 3 plantillas PDF sin errores
    for tpl, exp_pages in [("informe_geofisico", 2), ("ficha_vs30_nsr10", 1), ("resumen_ejecutivo", 1)]:
        rp = client.get(f"/api/campaigns/{cid}/export/pdf?template={tpl}&inline=1")
        assert rp.status_code == 200 and rp.content.startswith(b"%PDF-")
        reader = PdfReader(io.BytesIO(rp.content))
        assert len(reader.pages) == exp_pages, f"{tpl} expected {exp_pages} pages, got {len(reader.pages)}"

    # Excel 5 hojas con fórmula viva Vs30
    rx = client.get(f"/api/campaigns/{cid}/export/xlsx")
    assert rx.status_code == 200
    wb = load_workbook(io.BytesIO(rx.content), data_only=False)
    assert set(wb.sheetnames) == {"Resumen_NSR10", "SEV_1D", "ERT_2D", "Refraccion_Sismica", "MASW_Vs30"}
    assert "30/SUM" in str(wb["MASW_Vs30"]["E14"].value)

    # DXF & AutoLISP
    rd = client.get(f"/api/campaigns/{cid}/export/dxf")
    assert rd.status_code == 200 and b"GEOP-REFRACTOR-1" in rd.content
    rl = client.get(f"/api/campaigns/{cid}/export/lisp")
    assert rl.status_code == 200 and b"GEOPHYSDRAW" in rl.content
