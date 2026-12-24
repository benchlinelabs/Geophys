/* Benchline Geophys v1.0.0 — Lógica de interfaz, gráficas ECharts, vista previa PDF y atajos */
(function () {
  "use strict";

  const state = {
    campaigns: [],
    currentId: null,
    campaign: null,
    analysis: null,
    charts: {},
  };

  const $ = (id) => document.getElementById(id);

  function setStatus(msg) {
    const el = $("statusLeft");
    if (el) el.textContent = msg;
  }

  function isDark() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  function chartColors() {
    return isDark()
      ? { text: "#cbd5e1", grid: "#2b3646", bg: "transparent" }
      : { text: "#334155", grid: "#e2e8f0", bg: "transparent" };
  }

  function getChart(id) {
    const el = $(id);
    if (!el) return null;
    if (!state.charts[id]) state.charts[id] = echarts.init(el);
    return state.charts[id];
  }

  function resizeCharts() {
    Object.values(state.charts).forEach((ch) => {
      try { ch.resize(); } catch (_) {}
    });
  }

  async function api(url, opts = {}) {
    const res = await fetch(url, opts);
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  }

  function switchTab(tabId) {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === tabId));
    setTimeout(() => {
      resizeCharts();
      if (tabId === "t6") refreshPdfPreview();
    }, 60);
  }

  function closeMenus() {
    document.querySelectorAll(".menu-item.open").forEach((m) => m.classList.remove("open"));
  }

  async function loadCampaignList(selectId = null) {
    const data = await api("/api/campaigns");
    state.campaigns = data.campaigns || [];
    const sel = $("campaignSelect");
    sel.innerHTML = state.campaigns.map((c) => `<option value="${c.id}">${c.name}</option>`).join("");
    const target = selectId || (state.campaigns[0] && state.campaigns[0].id);
    if (target) {
      sel.value = String(target);
      await loadCampaign(Number(target));
    }
  }

  async function loadCampaign(cid) {
    setStatus("Cargando campaña geofísica…");
    const data = await api(`/api/campaigns/${cid}`);
    state.currentId = cid;
    state.campaign = data.campaign;
    state.analysis = data.analysis;
    populateForms();
    renderAll();
    setStatus(`Campaña cargada: ${state.campaign.name}`);
  }

  function populateForms() {
    const c = state.campaign;
    if (!c) return;
    $("sevArray").value = (c.sev && c.sev.array_type) || "schlumberger";
    if ($("sevInvMode")) $("sevInvMode").value = (c.sev && c.sev.inversion_mode) || "block";
    $("sevLayers").value = (c.sev && c.sev.n_layers) || 3;
    $("ertArray").value = (c.ert && c.ert.array_type) || "wenner";
    if ($("ertInvMode")) $("ertInvMode").value = (c.ert && c.ert.inversion_mode) || "smooth_l2";
    $("ertSpacing").value = (c.ert && c.ert.electrode_spacing_m) || 5.0;
    $("ertLambda").value = (c.ert && c.ert.damping_lambda) || 0.16;
    $("refLayers").value = (c.refraction && c.refraction.n_layers) || 3;
    $("refNu").value = (c.refraction && c.refraction.poisson_nu) || 0.32;
    $("maswAa").value = c.aa ?? 0.15;
    $("maswAv").value = c.av ?? 0.20;

    const cfg = c.report_config || {};
    $("cfgCode").value = cfg.project_code || "";
    $("cfgRev").value = cfg.revision || "Rev. 0";
    $("cfgCompany").value = cfg.company_name || "";
    $("cfgClient").value = cfg.client_name || c.client || "";
    $("cfgGeophys").value = cfg.geophysicist_name || "";
    $("cfgReviewer").value = cfg.reviewer_name || "";
    $("cfgApprover").value = cfg.approver_name || "";
    $("cfgContract").value = cfg.contract_ref || "";
    $("cfgEqErt").value = cfg.equipment_sev_ert || "";
    $("cfgEqSeis").value = cfg.equipment_seismic || "";
    $("cfgNotes").value = cfg.notes || "";

    const activeTpl = cfg.template_style || "informe_geofisico";
    document.querySelectorAll(".tpl-card").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tpl === activeTpl);
    });
  }

  function collectFromForms() {
    const c = state.campaign;
    if (!c) return null;
    // SEV table
    const sevRows = Array.from(document.querySelectorAll("#sevTbody tr")).map((tr) => ({
      ab2_m: Number(tr.querySelector(".in-ab2").value || 0),
      rho_app: Number(tr.querySelector(".in-rho").value || 0),
    })).filter((r) => r.ab2_m > 0 && r.rho_app > 0);

    // Refraction table
    const geoRows = Array.from(document.querySelectorAll("#refTbody tr")).map((tr) => ({
      x_m: Number(tr.querySelector(".in-x").value || 0),
      elev_m: Number(tr.querySelector(".in-el").value || 0),
      t_fwd_ms: Number(tr.querySelector(".in-tf").value || 0),
      t_rev_ms: Number(tr.querySelector(".in-tr").value || 0),
    }));

    // MASW layers table
    const maswLays = Array.from(document.querySelectorAll("#maswLayerTbody tr")).map((tr) => {
      const thkVal = tr.querySelector(".in-thk").value.trim();
      return {
        thickness_m: thkVal === "" ? null : Number(thkVal),
        vs_m_s: Number(tr.querySelector(".in-vs").value || 250),
      };
    });

    const activeTpl = document.querySelector(".tpl-card.active")?.dataset.tpl || "informe_geofisico";
    c.sev = { ...(c.sev || {}), array_type: $("sevArray").value, inversion_mode: $("sevInvMode")?.value || "block", n_layers: Number($("sevLayers").value || 3), readings: sevRows };
    c.ert = { ...(c.ert || {}), array_type: $("ertArray").value, inversion_mode: $("ertInvMode")?.value || "smooth_l2", electrode_spacing_m: Number($("ertSpacing").value || 5), damping_lambda: Number($("ertLambda").value || 0.16) };
    c.refraction = { ...(c.refraction || {}), n_layers: Number($("refLayers").value || 3), poisson_nu: Number($("refNu").value || 0.3), geophones: geoRows };
    c.masw = { ...(c.masw || {}), layers: maswLays };
    c.aa = Number($("maswAa").value || 0.15);
    c.av = Number($("maswAv").value || 0.20);
    c.report_config = {
      ...(c.report_config || {}),
      template_style: activeTpl,
      project_code: $("cfgCode").value,
      revision: $("cfgRev").value,
      company_name: $("cfgCompany").value,
      client_name: $("cfgClient").value,
      geophysicist_name: $("cfgGeophys").value,
      reviewer_name: $("cfgReviewer").value,
      approver_name: $("cfgApprover").value,
      contract_ref: $("cfgContract").value,
      equipment_sev_ert: $("cfgEqErt").value,
      equipment_seismic: $("cfgEqSeis").value,
      notes: $("cfgNotes").value,
    };
    return c;
  }

  async function saveAndAnalyze() {
    const payload = collectFromForms();
    if (!payload || !state.currentId) return;
    setStatus("Ejecutando inversiones SEV, ERT 2D, Refracción GRM y MASW…");
    const data = await api(`/api/campaigns/${state.currentId}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    state.campaign = data.campaign;
    state.analysis = data.analysis;
    renderAll();
    if ($("t6").classList.contains("active")) refreshPdfPreview();
    setStatus("Inversiones completadas y guardadas sin errores.");
  }

  function renderAll() {
    renderKpis();
    renderSev();
    renderErt();
    renderRefraction();
    renderMasw();
    renderBoreholes();
  }

  function renderKpis() {
    const an = state.analysis || {};
    const m = an.masw || {};
    const nsr = m.nsr10 || {};
    const s = an.sev || {};
    const dz = s.dar_zarrouk || {};
    const e = an.ert || {};
    const r = an.refraction || {};
    const lastRef = (r.layers || []).slice(-1)[0];

    $("kpiNsr").textContent = `Perfil ${nsr.site_class_nsr10 || "-"}`;
    $("kpiNsrSub").textContent = `Fa=${(nsr.fa ?? 0).toFixed(2)} · Fv=${(nsr.fv ?? 0).toFixed(2)} · T0=${(m.t0_s ?? 0).toFixed(3)}s`;
    $("kpiVs30").textContent = `${(m.vs30_m_s ?? 0).toFixed(1)} m/s`;
    $("kpiVs30Sub").textContent = m.liquefaction_alert ? "Alerta licuación (<200 m/s)" : "Sin alerta licuación";
    $("kpiSev").textContent = `RMS ${(s.rms_pct ?? 0).toFixed(2)}%`;
    $("kpiSevSub").textContent = `Curva ${s.curve_type || "-"} · S=${(dz.total_S_siemens ?? 0).toFixed(3)} S`;
    $("kpiErt").textContent = `RMS ${(e.rms_pct ?? 0).toFixed(2)}%`;
    $("kpiErtSub").textContent = `DOI ${(e.doi_max_m ?? 0).toFixed(1)} m · ${(e.rho_min ?? 0).toFixed(0)}–${(e.rho_max ?? 0).toFixed(0)} Ω·m`;
    $("kpiRef").textContent = lastRef ? `${lastRef.vp_m_s.toFixed(0)} m/s` : "—";
    $("kpiRefSub").textContent = lastRef ? lastRef.cat_tractor : "—";
  }

  function renderSev() {
    const s = (state.analysis && state.analysis.sev) || {};
    const readings = (state.campaign && state.campaign.sev && state.campaign.sev.readings) || [];
    const curveMap = new Map((s.curve || []).map((c) => [c.ab2_m, c]));
    $("sevRmsChip").textContent = `RMS ${(s.rms_pct ?? 0).toFixed(2)}% · Tipo ${s.curve_type || "-"}`;

    $("sevTbody").innerHTML = readings.map((r) => {
      const m = curveMap.get(Number(r.ab2_m)) || {};
      return `<tr>
        <td><input type="number" step="0.5" class="in-ab2" value="${r.ab2_m}"/></td>
        <td><input type="number" step="0.1" class="in-rho" value="${r.rho_app}"/></td>
        <td>${m.rho_calc ?? "—"}</td>
        <td>${m.err_pct != null ? m.err_pct + "%" : "—"}</td>
        <td><button type="button" class="btn-del" onclick="this.closest('tr').remove()">×</button></td>
      </tr>`;
    }).join("");

    $("sevModelTbody").innerHTML = (s.layers || []).map((l) => `<tr>
      <td><strong>${l.layer}</strong></td>
      <td>${l.depth_from_m} – ${l.depth_to_m ?? "∞"}</td>
      <td>${l.thickness_m ?? "∞"}</td>
      <td><strong>${l.rho_ohm_m}</strong></td>
      <td>${l.longitudinal_S}</td>
      <td>${l.transverse_T}</td>
      <td style="text-align:left;">${l.lithology}</td>
    </tr>`).join("");

    const ch = getChart("chartSev");
    if (!ch || !(s.curve || []).length) return;
    const col = chartColors();
    ch.setOption({
      backgroundColor: col.bg,
      tooltip: { trigger: "axis" },
      legend: { textStyle: { color: col.text } },
      grid: { left: 56, right: 20, top: 32, bottom: 40 },
      xAxis: { type: "log", name: "AB/2 (m)", nameLocation: "middle", nameGap: 24, axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
      yAxis: { type: "log", name: "ρa (Ω·m)", axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
      series: [
        { name: "Campo (obs.)", type: "scatter", symbolSize: 8, itemStyle: { color: "#1d4ed8" }, data: s.curve.map((p) => [p.ab2_m, p.rho_obs]) },
        { name: "Modelo 1D O'Neill", type: "line", smooth: true, lineStyle: { width: 2.5, color: "#6d28d9" }, showSymbol: false, data: s.curve.map((p) => [p.ab2_m, p.rho_calc]) },
      ],
    }, true);
  }

  const COLORMAPS = {
    zond_jet: ["#0b2b8a", "#0284c7", "#10b981", "#facc15", "#ea580c", "#991b1b"],
    turbo: ["#1d4ed8", "#06b6d4", "#10b981", "#f59e0b", "#b91c1c"],
    viridis: ["#440154", "#3b528b", "#21918c", "#5ec962", "#fde725"],
  };

  function renderErt() {
    const e = (state.analysis && state.analysis.ert) || {};
    $("ertRmsChip").textContent = `RMS ${(e.rms_pct ?? 0).toFixed(2)}% · DOI ${(e.doi_max_m ?? 0).toFixed(1)} m (${(e.inversion_mode || "smooth_l2").toUpperCase()})`;
    if ($("ertPseudoChip")) $("ertPseudoChip").textContent = `${e.n_points || 0} lecturas · ${e.array_type || ""}`;
    const anoms = e.anomalies || [];
    $("ertAnomaliesBox").innerHTML = anoms.length
      ? anoms.map((a) => `<div><strong>${a.type}</strong><br/>x = ${a.x_range_m[0]}–${a.x_range_m[1]} m · z = ${a.z_range_m[0]}–${a.z_range_m[1]} m<br/><span style="color:var(--muted);">${a.interpretation}</span></div>`).join("")
      : "<div>Sin anomalías extremas fuera del patrón estratigráfico.</div>";

    const col = chartColors();
    const cmap = COLORMAPS[$("ertColormap")?.value || "zond_jet"] || COLORMAPS.zond_jet;

    // 1. Curva de convergencia RMS por iteración (ZondRes2D)
    const chConv = getChart("chartErtConv");
    if (chConv && (e.rms_history || []).length) {
      chConv.setOption({
        backgroundColor: col.bg,
        grid: { left: 36, right: 10, top: 12, bottom: 22 },
        xAxis: { type: "category", data: e.rms_history.map((h) => `It.${h.iter}`), axisLabel: { color: col.text, fontSize: 10 } },
        yAxis: { type: "value", axisLabel: { color: col.text, fontSize: 10, formatter: "{value}%" }, splitLine: { lineStyle: { color: col.grid } } },
        series: [{ type: "line", smooth: true, itemStyle: { color: "#6d28d9" }, data: e.rms_history.map((h) => h.rms_pct) }],
      }, true);
    }

    // 2. Seudosección Observada vs Calculada (ZondRes2D Panel Superior)
    const chPs = getChart("chartErtPseudo");
    if (chPs && (e.pseudosection || []).length) {
      const pVals = e.pseudosection.map((p) => Math.log10(Math.max(0.5, p.rho_obs)));
      chPs.setOption({
        backgroundColor: col.bg,
        tooltip: {
          formatter: (p) => {
            const d = e.pseudosection[p.dataIndex];
            return `x=${d.x_m} m · z_eff=${d.z_m} m<br/>ρa obs = <strong>${d.rho_obs} Ω·m</strong><br/>ρa calc = ${d.rho_calc} Ω·m (Err ${d.err_pct}%)`;
          },
        },
        grid: { left: 52, right: 64, top: 14, bottom: 34 },
        xAxis: { type: "value", name: "x (m)", nameLocation: "middle", nameGap: 20, axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        yAxis: { type: "value", inverse: true, name: "z_eff (m)", axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        visualMap: {
          min: Math.min(...pVals), max: Math.max(...pVals), dimension: 2, orient: "vertical", right: 6, top: "center",
          inRange: { color: cmap }, textStyle: { color: col.text }, formatter: (v) => `${Math.pow(10, v).toFixed(0)}Ω`,
        },
        series: [{ type: "scatter", symbol: "rect", symbolSize: [14, 11], data: e.pseudosection.map((p) => [p.x_m, p.z_m, Math.log10(Math.max(0.5, p.rho_obs))]) }],
      }, true);
    }

    // 3. Modelo Invertido 2D
    const ch = getChart("chartErt");
    if (!ch || !(e.x_centers || []).length) return;
    const xs = e.x_centers.map((v) => `${v.toFixed(0)}m`);
    const zs = e.z_centers.map((v) => `${v.toFixed(1)}m`);
    const hm = [];
    (e.log_rho_grid || []).forEach((row, iz) => {
      row.forEach((v, ix) => hm.push([ix, iz, v]));
    });
    const vals = hm.map((h) => h[2]);
    const vmin = Math.min(...vals);
    const vmax = Math.max(...vals);

    ch.setOption({
      backgroundColor: col.bg,
      tooltip: {
        formatter: (p) => {
          const [ix, iz, lv] = p.value;
          const rho = Math.pow(10, lv);
          return `x = ${e.x_centers[ix].toFixed(1)} m<br/>z = ${e.z_centers[iz].toFixed(1)} m<br/><strong>ρ = ${rho.toFixed(1)} Ω·m</strong> (log10=${lv.toFixed(2)})`;
        },
      },
      grid: { left: 56, right: 64, top: 18, bottom: 42 },
      xAxis: { type: "category", data: xs, name: "Distancia (m)", nameLocation: "middle", nameGap: 24, axisLabel: { color: col.text } },
      yAxis: { type: "category", data: zs, inverse: true, name: "Prof. (m)", axisLabel: { color: col.text } },
      visualMap: {
        min: vmin, max: vmax, calculable: true, orient: "vertical", right: 6, top: "center",
        inRange: { color: cmap },
        textStyle: { color: col.text },
        formatter: (v) => `${Math.pow(10, v).toFixed(0)}Ω`,
      },
      series: [{ type: "heatmap", data: hm, emphasis: { itemStyle: { borderColor: "#fff", borderWidth: 1 } } }],
    }, true);
  }

  function renderRefraction() {
    const r = (state.analysis && state.analysis.refraction) || {};
    const geos = (state.campaign && state.campaign.refraction && state.campaign.refraction.geophones) || [];
    $("refTbody").innerHTML = geos.map((g) => `<tr>
      <td><input type="number" step="1" class="in-x" value="${g.x_m}"/></td>
      <td><input type="number" step="0.1" class="in-el" value="${g.elev_m ?? 0}"/></td>
      <td><input type="number" step="0.1" class="in-tf" value="${g.t_fwd_ms}"/></td>
      <td><input type="number" step="0.1" class="in-tr" value="${g.t_rev_ms ?? 0}"/></td>
      <td><button type="button" class="btn-del" onclick="this.closest('tr').remove()">×</button></td>
    </tr>`).join("");

    $("refModelTbody").innerHTML = (r.layers || []).map((l) => `<tr>
      <td><strong>${l.layer}</strong></td>
      <td><strong>${l.vp_m_s}</strong></td>
      <td>${l.depth_from_m} – ${l.depth_to_m ?? "∞"}</td>
      <td>${l.ed_mpa}</td>
      <td>${l.cat_tractor}</td>
      <td style="text-align:left;">${l.excavability}</td>
    </tr>`).join("");

    const prof = r.grm_profile || [];
    const col = chartColors();
    const chD = getChart("chartDromo");
    if (chD && prof.length) {
      chD.setOption({
        backgroundColor: col.bg,
        tooltip: { trigger: "axis" },
        legend: { textStyle: { color: col.text } },
        grid: { left: 48, right: 16, top: 30, bottom: 36 },
        xAxis: { type: "value", name: "x (m)", nameLocation: "middle", nameGap: 22, axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        yAxis: { type: "value", name: "t (ms)", axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        series: [
          { name: "Directo", type: "line", itemStyle: { color: "#1d4ed8" }, data: prof.map((p) => [p.x_m, p.t_fwd_ms]) },
          { name: "Reverso", type: "line", itemStyle: { color: "#b45309" }, data: prof.map((p) => [p.x_m, p.t_rev_ms]) },
        ],
      }, true);
    }
    const chG = getChart("chartGrm");
    if (chG && prof.length) {
      const series = [
        { name: "Refractor 1 (z1)", type: "line", areaStyle: { opacity: 0.25 }, itemStyle: { color: "#0f766e" }, data: prof.map((p) => [p.x_m, p.z_refractor1_m]) },
      ];
      if (prof[0].z_refractor2_m != null) {
        series.push({ name: "Refractor 2 (z2)", type: "line", areaStyle: { opacity: 0.22 }, itemStyle: { color: "#6d28d9" }, data: prof.map((p) => [p.x_m, p.z_refractor2_m]) });
      }
      chG.setOption({
        backgroundColor: col.bg,
        tooltip: { trigger: "axis" },
        legend: { textStyle: { color: col.text } },
        grid: { left: 48, right: 16, top: 30, bottom: 36 },
        xAxis: { type: "value", name: "x (m)", nameLocation: "middle", nameGap: 22, axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        yAxis: { type: "value", inverse: true, name: "Prof. (m)", axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        series,
      }, true);
    }
  }

  function renderMasw() {
    const m = (state.analysis && state.analysis.masw) || {};
    const nsr = m.nsr10 || {};
    const layers = m.layers || [];
    $("maswLayerTbody").innerHTML = layers.map((l) => `<tr>
      <td><strong>${l.layer}</strong></td>
      <td><input type="number" step="0.5" class="in-thk" value="${l.thickness_m ?? ""}" placeholder="∞"/></td>
      <td><input type="number" step="5" class="in-vs" value="${l.vs_m_s}"/></td>
      <td>${l.gmax_mpa}</td>
      <td><button type="button" class="btn-del" onclick="this.closest('tr').remove()">×</button></td>
    </tr>`).join("");

    $("maswNormBox").innerHTML = `
      <div><strong>NSR-10 Título A.2.4 / ASCE 7-22:</strong> Perfil Tipo <strong>${nsr.site_class_nsr10 || "-"}</strong> — ${nsr.description || ""}</div>
      <div><strong>Amplificación Sísmica:</strong> Fa = <strong>${(nsr.fa ?? 1).toFixed(3)}</strong> (Aa=${nsr.aa}) · Fv = <strong>${(nsr.fv ?? 1).toFixed(3)}</strong> (Av=${nsr.av})</div>
      <div><strong>Periodo Fundamental T0 (30 m):</strong> ${(m.t0_s ?? 0).toFixed(3)} s · <strong>Eurocode 8:</strong> ${nsr.site_class_ec8 || "-"}</div>
    `;

    const col = chartColors();
    const chDisp = getChart("chartDisp");
    if (chDisp && (m.dispersion || []).length) {
      chDisp.setOption({
        backgroundColor: col.bg,
        tooltip: { trigger: "axis" },
        legend: { textStyle: { color: col.text } },
        grid: { left: 52, right: 16, top: 30, bottom: 38 },
        xAxis: { type: "value", name: "Frecuencia f (Hz)", nameLocation: "middle", nameGap: 24, axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        yAxis: { type: "value", name: "Vr (m/s)", axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        series: [
          { name: "Dispersión campo", type: "scatter", symbolSize: 8, itemStyle: { color: "#0f766e" }, data: m.dispersion.map((d) => [d.freq_hz, d.vr_m_s]) },
          { name: "Modelo ajustado", type: "line", smooth: true, showSymbol: false, lineStyle: { color: "#6d28d9", width: 2.2 }, data: m.dispersion.map((d) => [d.freq_hz, d.vr_calc_m_s]) },
        ],
      }, true);
    }

    const chVs = getChart("chartVs");
    if (chVs && layers.length) {
      const pts = [];
      layers.forEach((l) => {
        pts.push([l.vs_m_s, l.depth_from_m], [l.vs_m_s, l.depth_to_m]);
      });
      chVs.setOption({
        backgroundColor: col.bg,
        tooltip: { trigger: "axis" },
        legend: { textStyle: { color: col.text } },
        grid: { left: 52, right: 18, top: 30, bottom: 38 },
        xAxis: { type: "value", name: "Vs (m/s)", nameLocation: "middle", nameGap: 24, axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        yAxis: { type: "value", inverse: true, name: "Prof. (m)", axisLabel: { color: col.text }, splitLine: { lineStyle: { color: col.grid } } },
        series: [
          { name: "Perfil Vs(z)", type: "line", lineStyle: { width: 2.8, color: "#143452" }, showSymbol: false, data: pts },
          {
            name: `Vs30 = ${m.vs30_m_s} m/s`,
            type: "line",
            lineStyle: { type: "dashed", width: 2, color: "#c85a17" },
            showSymbol: false,
            data: [[m.vs30_m_s, 0], [m.vs30_m_s, 30]],
          },
        ],
      }, true);
    }
  }

  function renderBoreholes() {
    const bhs = (state.campaign && state.campaign.boreholes) || [];
    $("bhTbody").innerHTML = bhs.length
      ? bhs.map((b) => `<tr>
          <td><strong>${b.name}</strong></td>
          <td>${b.x_m} m</td>
          <td>${b.depth_total_m} m</td>
          <td>${b.water_level_m ?? "—"}</td>
          <td style="text-align:left;">${(b.strata || []).map((s) => `${s.uscs} (${s.depth_from_m}-${s.depth_to_m}m)`).join(", ")}</td>
        </tr>`).join("")
      : `<tr><td colspan="5" style="color:var(--muted);">Sin sondeos superpuestos. Usa "Importar .GLOGS" desde Benchline Logs.</td></tr>`;
  }

  function refreshPdfPreview() {
    if (!state.currentId) return;
    const tpl = document.querySelector(".tpl-card.active")?.dataset.tpl || "informe_geofisico";
    $("pdfPreviewFrame").src = `/api/campaigns/${state.currentId}/export/pdf?template=${encodeURIComponent(tpl)}&inline=1&t=${Date.now()}`;
  }

  function triggerExport(kind) {
    if (!state.currentId) return;
    const tpl = document.querySelector(".tpl-card.active")?.dataset.tpl || "informe_geofisico";
    const map = {
      pdf: `/api/campaigns/${state.currentId}/export/pdf?template=${encodeURIComponent(tpl)}`,
      "pdf-informe": `/api/campaigns/${state.currentId}/export/pdf?template=informe_geofisico`,
      "pdf-vs30": `/api/campaigns/${state.currentId}/export/pdf?template=ficha_vs30_nsr10`,
      "pdf-resumen": `/api/campaigns/${state.currentId}/export/pdf?template=resumen_ejecutivo`,
      xlsx: `/api/campaigns/${state.currentId}/export/xlsx`,
      dxf: `/api/campaigns/${state.currentId}/export/dxf`,
      lisp: `/api/campaigns/${state.currentId}/export/lisp`,
    };
    if (map[kind]) window.open(map[kind], "_blank");
  }

  function bindUpload(inputId, cfgKey) {
    $(inputId)?.addEventListener("change", (ev) => {
      const f = ev.target.files?.[0];
      if (!f || !state.campaign) return;
      const rd = new FileReader();
      rd.onload = () => {
        state.campaign.report_config = { ...(state.campaign.report_config || {}), [cfgKey]: rd.result };
        setStatus(`Imagen cargada (${cfgKey}). Pulsa Guardar y Previsualizar.`);
      };
      rd.readAsDataURL(f);
    });
  }

  async function uploadGlogs(file) {
    if (!file || !state.currentId) return;
    const fd = new FormData();
    fd.append("file", file);
    const data = await api(`/api/campaigns/${state.currentId}/import-glogs`, { method: "POST", body: fd });
    state.campaign = data.campaign;
    state.analysis = data.analysis;
    renderAll();
    setStatus(`Importados ${data.imported_count} sondeo(s) desde .GLOGS.`);
  }

  function toggleTheme() {
    if (isDark()) document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", "dark");
    renderAll();
  }

  function initEvents() {
    // Desktop menubar click-to-open
    document.querySelectorAll(".menu-trigger").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const item = btn.closest(".menu-item");
        const wasOpen = item.classList.contains("open");
        closeMenus();
        if (!wasOpen) item.classList.add("open");
      });
    });
    document.addEventListener("click", closeMenus);

    document.querySelectorAll(".tab-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
    document.querySelectorAll("[data-goto]").forEach((b) => b.addEventListener("click", () => { closeMenus(); switchTab(b.dataset.goto); }));
    document.querySelectorAll("[data-export]").forEach((b) => b.addEventListener("click", () => { closeMenus(); triggerExport(b.dataset.export); }));
    document.querySelectorAll("[data-preset]").forEach((b) => b.addEventListener("click", async () => {
      closeMenus();
      const d = await api(`/api/campaigns/preset/${b.dataset.preset}`, { method: "POST" });
      await loadCampaignList(d.id);
    }));

    $("campaignSelect").addEventListener("change", (e) => loadCampaign(Number(e.target.value)));
    $("presetSelect").addEventListener("change", async (e) => {
      const k = e.target.value;
      if (!k) return;
      e.target.value = "";
      const d = await api(`/api/campaigns/preset/${k}`, { method: "POST" });
      await loadCampaignList(d.id);
    });

    $("btnCalcAll").addEventListener("click", saveAndAnalyze);
    $("mnRunAll").addEventListener("click", () => { closeMenus(); saveAndAnalyze(); });
    $("mnSave").addEventListener("click", () => { closeMenus(); saveAndAnalyze(); });
    $("ertColormap")?.addEventListener("change", renderErt);
    $("sevInvMode")?.addEventListener("change", saveAndAnalyze);
    $("ertInvMode")?.addEventListener("change", saveAndAnalyze);
    const modelBuffer = [];
    $("btnSnapModel")?.addEventListener("click", () => {
      if (!state.analysis || !state.analysis.sev) return;
      if (modelBuffer.length >= 5) modelBuffer.shift();
      modelBuffer.push({
        label: `M${modelBuffer.length + 1}`,
        mode: state.analysis.sev.inversion_mode,
        rms: state.analysis.sev.rms_pct,
        n: state.analysis.sev.n_layers,
      });
      $("modelBufferBar").innerHTML = modelBuffer.map((m) => `<span class="chip">${m.label}: ${m.mode === "smooth" ? "Occam" : m.n + "c"} · RMS ${m.rms}%</span>`).join("");
    });
    $("btnInvertErt").addEventListener("click", saveAndAnalyze);
    $("btnSaveCfg").addEventListener("click", saveAndAnalyze);
    $("btnReloadPdf").addEventListener("click", refreshPdfPreview);
    $("mnRefreshPreview").addEventListener("click", () => { closeMenus(); switchTab("t6"); });

    $("btnTopPdf").addEventListener("click", () => triggerExport("pdf"));
    $("btnTopVs30").addEventListener("click", () => triggerExport("pdf-vs30"));
    $("btnTopXlsx").addEventListener("click", () => triggerExport("xlsx"));
    $("btnTheme").addEventListener("click", toggleTheme);
    $("mnTheme").addEventListener("click", () => { closeMenus(); toggleTheme(); });

    $("btnAddSevRow").addEventListener("click", () => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td><input type="number" step="0.5" class="in-ab2" value="120"/></td><td><input type="number" step="0.1" class="in-rho" value="250"/></td><td>—</td><td>—</td><td><button type="button" class="btn-del" onclick="this.closest('tr').remove()">×</button></td>`;
      $("sevTbody").appendChild(tr);
    });
    $("btnAddGeoRow").addEventListener("click", () => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td><input type="number" step="1" class="in-x" value="64"/></td><td><input type="number" step="0.1" class="in-el" value="2554"/></td><td><input type="number" step="0.1" class="in-tf" value="44"/></td><td><input type="number" step="0.1" class="in-tr" value="0"/></td><td><button type="button" class="btn-del" onclick="this.closest('tr').remove()">×</button></td>`;
      $("refTbody").appendChild(tr);
    });
    $("btnAddMaswRow").addEventListener("click", () => {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>+</td><td><input type="number" step="0.5" class="in-thk" value="5"/></td><td><input type="number" step="5" class="in-vs" value="400"/></td><td>—</td><td><button type="button" class="btn-del" onclick="this.closest('tr').remove()">×</button></td>`;
      $("maswLayerTbody").appendChild(tr);
    });

    document.querySelectorAll(".tpl-card").forEach((btn) => {
      btn.addEventListener("click", async () => {
        document.querySelectorAll(".tpl-card").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        await saveAndAnalyze();
        refreshPdfPreview();
      });
    });

    $("glogsFileInput").addEventListener("change", (e) => uploadGlogs(e.target.files?.[0]));
    $("hiddenGlogsInput").addEventListener("change", (e) => uploadGlogs(e.target.files?.[0]));
    $("mnImportGlogs").addEventListener("click", () => { closeMenus(); $("hiddenGlogsInput").click(); });

    bindUpload("upLogoCompany", "logo_company_b64");
    bindUpload("upLogoClient", "logo_client_b64");
    bindUpload("upSigOp", "sig_operator_b64");
    bindUpload("upSigRev", "sig_reviewer_b64");
    bindUpload("upSigApp", "sig_approver_b64");

    window.addEventListener("resize", resizeCharts);
    document.addEventListener("keydown", (e) => {
      if (e.key === "F1") { e.preventDefault(); window.GeophysHelp?.open("workflow"); }
      else if (e.key === "F5") { e.preventDefault(); saveAndAnalyze(); }
      else if (e.ctrlKey && e.key.toLowerCase() === "s") { e.preventDefault(); saveAndAnalyze(); }
      else if (e.ctrlKey && e.key.toLowerCase() === "p") { e.preventDefault(); triggerExport("pdf"); }
      else if (e.altKey && ["1","2","3","4","5","6"].includes(e.key)) { e.preventDefault(); switchTab("t" + e.key); }
      else if (e.key === "Escape") { closeMenus(); window.GeophysHelp?.close(); }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    initEvents();
    loadCampaignList();
  });
})();
