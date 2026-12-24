/* Centro de Ayuda, QA Benchmarks y Simulador Interactivo de Refracción Sísmica — Benchline Geophys */
(function () {
  "use strict";

  const modal = () => document.getElementById("helpModal");
  const box = () => document.getElementById("helpContent");

  const TOPICS = {
    workflow: `
      <h4>Flujo de Trabajo Recomendado (5 pasos)</h4>
      <ol>
        <li><strong>Seleccionar o crear campaña:</strong> carga un caso de referencia en la barra superior o edita los datos de campo de SEV, ERT, Refracción y MASW.</li>
        <li><strong>Invertir SEV 1D y ERT 2D:</strong> ajusta número de capas o factor de suavizado Occam λ y pulsa <code>F5</code> para obtener el modelo geoeléctrico, Dar Zarrouk (<code>S, T</code>) y anomalías 2D.</li>
        <li><strong>Evaluar Refracción Sísmica (GRM):</strong> ingresa tiempos directo y reverso para determinar velocidades reales <code>Vp</code>, buzamiento, perfil 2D de refractores y excavabilidad Caterpillar.</li>
        <li><strong>Clasificar Perfil Sísmico Vs30 (NSR-10 A.2.4):</strong> define <code>Aa</code> y <code>Av</code> para calcular automáticamente <code>Vs30</code>, Perfil <code>A–E</code>, <code>Fa</code>, <code>Fv</code> y periodo <code>T0</code>.</li>
        <li><strong>Integrar .GLOGS y Exportar:</strong> importa sondeos desde Benchline Logs, previsualiza el PDF en la Pestaña 6 y descarga Informe PDF, Certificado Vs30, Excel formulado y AutoCAD DXF/LISP.</li>
      </ol>`,
    methods: `
      <h4>Formulación Física y Normativa</h4>
      <ul>
        <li><strong>SEV 1D (ASTM G57 / D6431):</strong> modelado directo por filtro lineal de O'Neill (1975) para Schlumberger e integración Bessel <code>J0</code> para Wenner; inversión amortiguada Trust-Region en espacio logarítmico; parámetros Dar Zarrouk <code>S = Σ(h/ρ)</code> y <code>T = Σ(h·ρ)</code>.</li>
        <li><strong>Tomografía ERT 2D (ASTM D6431):</strong> inversión regularizada L2 <code>(JᵀJ + λCᵀC)Δm = JᵀΔd</code> con kernel de sensibilidad Fréchet y profundidad mediana de Edwards (1977).</li>
        <li><strong>Refracción Sísmica (ASTM D5777):</strong> segmentación óptima por mínimos cuadrados, media armónica de velocidades aparentes, Tiempo de Intercepto, perfil 2D Plus-Minus (Hagedoorn/GRM) y tabla de excavabilidad Caterpillar.</li>
        <li><strong>MASW / Vs30 (ASTM D7400 · NSR-10 A.2.4 · ASCE 7-22):</strong> media armónica exacta <code>Vs30 = 30 / Σ(d_i / Vs_i)</code> e interpolación lineal de factores <code>Fa</code> y <code>Fv</code>.</li>
      </ul>`,
    shortcuts: `
      <h4>Atajos de Teclado Globales</h4>
      <table class="res-tbl">
        <thead><tr><th>Atajo</th><th>Acción</th></tr></thead>
        <tbody>
          <tr><td><code>F5</code> / <code>Ctrl+S</code></td><td>Guardar y ejecutar todas las inversiones</td></tr>
          <tr><td><code>Ctrl+P</code></td><td>Exportar informe PDF de la plantilla activa</td></tr>
          <tr><td><code>Alt+1</code> .. <code>Alt+6</code></td><td>Cambiar directamente entre pestañas 1 a 6</td></tr>
          <tr><td><code>F1</code></td><td>Abrir Centro Técnico y Validación QA</td></tr>
          <tr><td><code>Esc</code></td><td>Cerrar menús o ventana de ayuda</td></tr>
        </tbody>
      </table>`,
    about: `
      <h4>Benchline Geophys v1.0.0</h4>
      <p>Software abierto de escritorio para geofísica aplicada (SEV 1D, ERT 2D, Refracción Sísmica GRM y MASW Vs30), parte de la suite abierta <strong>Benchline</strong>.</p>
      <p>Licencia <strong>MIT</strong> · Ejecución 100% local offline · Windows Setup &amp; Portable .ZIP, macOS, Linux y Python.</p>`,
  };

  function renderSim() {
    box().innerHTML = `
      <h4>Simulador Interactivo de Refracción Sísmica (Ley de Snell)</h4>
      <p>Ajusta las velocidades <code>V1</code>, <code>V2</code> y la profundidad del refractor <code>z1</code> para observar el ángulo crítico <code>ic = arcsin(V1/V2)</code>, la distancia crítica y el tiempo de intercepto <code>ti</code>.</p>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:10px;">
        <label>V1 Suelo (m/s): <strong id="simV1Val">450</strong><input type="range" id="simV1" min="250" max="900" step="25" value="450"/></label>
        <label>V2 Roca (m/s): <strong id="simV2Val">2200</strong><input type="range" id="simV2" min="1100" max="4200" step="50" value="2200"/></label>
        <label>Profundidad z1 (m): <strong id="simZ1Val">5.0</strong><input type="range" id="simZ1" min="1.5" max="15" step="0.5" value="5.0"/></label>
      </div>
      <svg id="simRefSvg" viewBox="0 0 620 210" width="100%" style="background:var(--surface-2);border:1px solid var(--border);border-radius:6px;"></svg>
      <div id="simRefReadout" style="margin-top:8px;font-family:Consolas,monospace;font-size:12px;"></div>
    `;
    const draw = () => {
      const v1 = Number(document.getElementById("simV1").value);
      const v2 = Number(document.getElementById("simV2").value);
      const z1 = Number(document.getElementById("simZ1").value);
      document.getElementById("simV1Val").textContent = v1;
      document.getElementById("simV2Val").textContent = v2;
      document.getElementById("simZ1Val").textContent = z1.toFixed(1);
      const ic = Math.asin(Math.min(0.95, v1 / v2));
      const xc = 2 * z1 * Math.sqrt((v2 + v1) / (v2 - v1));
      const ti = (2 * z1 * Math.cos(ic)) / v1 * 1000;
      const ySurf = 42, yRef = Math.min(175, ySurf + z1 * 8.2);
      const dxCrit = Math.min(180, (yRef - ySurf) * Math.tan(ic));
      document.getElementById("simRefSvg").innerHTML = `
        <rect x="0" y="${ySurf}" width="620" height="${yRef - ySurf}" fill="#e9d8a6" fill-opacity="0.55"/>
        <rect x="0" y="${yRef}" width="620" height="${210 - yRef}" fill="#64748b" fill-opacity="0.45"/>
        <line x1="0" y1="${ySurf}" x2="620" y2="${ySurf}" stroke="#0f172a" stroke-width="2"/>
        <line x1="0" y1="${yRef}" x2="620" y2="${yRef}" stroke="#143452" stroke-width="2" stroke-dasharray="6,4"/>
        <circle cx="48" cy="${ySurf}" r="6" fill="#dc2626"/>
        <line x1="48" y1="${ySurf}" x2="540" y2="${ySurf}" stroke="#1d4ed8" stroke-width="2" stroke-dasharray="4,3"/>
        <polyline points="48,${ySurf} ${48 + dxCrit},${yRef} ${540 - dxCrit},${yRef} 540,${ySurf}" fill="none" stroke="#6d28d9" stroke-width="2.6"/>
        <text x="58" y="${ySurf - 10}" font-size="11" fill="#0f172a" font-weight="700">Disparo (x=0)</text>
        <text x="480" y="${ySurf - 10}" font-size="11" fill="#6d28d9" font-weight="700">Onda Refractada (V2)</text>
        <text x="16" y="${(ySurf + yRef) / 2 + 4}" font-size="11" fill="#334155">Capa 1 · V1 = ${v1} m/s</text>
        <text x="16" y="${Math.min(200, yRef + 22)}" font-size="11" fill="#0f172a" font-weight="700">Refractor · V2 = ${v2} m/s · z1 = ${z1.toFixed(1)} m</text>
      `;
      document.getElementById("simRefReadout").textContent =
        `Ángulo crítico ic = ${(ic * 180 / Math.PI).toFixed(1)}° | Tiempo intercepto ti = ${ti.toFixed(2)} ms | Distancia de cruce xc = ${xc.toFixed(1)} m`;
    };
    ["simV1", "simV2", "simZ1"].forEach((id) => document.getElementById(id).addEventListener("input", draw));
    draw();
  }

  async function renderQa() {
    box().innerHTML = "<p>Ejecutando batería de validación numérica (ASTM G57 / D5777 / D6431 / NSR-10 A.2.4)…</p>";
    try {
      const res = await fetch("/api/benchmarks/verify");
      const d = await res.json();
      const rows = (d.benchmarks || []).map((b) => `<tr>
        <td><code>${b.id}</code></td>
        <td style="text-align:left;">${b.case}</td>
        <td>${b.ref}</td>
        <td>${b.calc}</td>
        <td class="${b.pass ? "qa-pass" : "qa-fail"}">${b.pass ? "VERIFICADO" : "FALLA"}</td>
      </tr>`).join("");
      box().innerHTML = `
        <h4>Resultados de Autodiagnóstico QA (${d.all_passed ? "100% VERIFICADO" : "REVISAR"})</h4>
        <table class="res-tbl">
          <thead><tr><th>Código</th><th>Caso de Verificación</th><th>Referencia</th><th>Calculado</th><th>Estado</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>`;
    } catch (err) {
      box().innerHTML = `<p class="qa-fail">Error ejecutando QA: ${err}</p>`;
    }
  }

  function showTopic(topic) {
    document.querySelectorAll(".help-nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.helpTab === topic));
    if (topic === "qa") renderQa();
    else if (topic === "sim") renderSim();
    else box().innerHTML = TOPICS[topic] || TOPICS.workflow;
  }

  window.GeophysHelp = {
    open(topic = "workflow") {
      modal().classList.add("open");
      modal().setAttribute("aria-hidden", "false");
      showTopic(topic);
    },
    close() {
      modal().classList.remove("open");
      modal().setAttribute("aria-hidden", "true");
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    document.getElementById("btnTopHelp")?.addEventListener("click", () => window.GeophysHelp.open("workflow"));
    document.getElementById("mnQaBench")?.addEventListener("click", () => window.GeophysHelp.open("qa"));
    document.getElementById("btnCloseHelp")?.addEventListener("click", () => window.GeophysHelp.close());
    document.querySelectorAll("[data-help]").forEach((b) => b.addEventListener("click", () => window.GeophysHelp.open(b.dataset.help)));
    document.querySelectorAll(".help-nav-btn").forEach((b) => b.addEventListener("click", () => showTopic(b.dataset.helpTab)));
  });
})();
