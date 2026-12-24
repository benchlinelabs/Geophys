# Benchline Geophys v1.0.0

Software de escritorio de código abierto (**MIT**) para **Geofísica Aplicada** — procesamiento, inversión e interpretación de **Sondeos Eléctricos Verticales (SEV 1D)**, **Tomografías de Resistividad Eléctrica (ERT 2D)**, **Refracción Sísmica (GRM / Plus-Minus)** y **Perfiles MASW `Vs30` (NSR-10 Título A.2.4 / ASCE 7-22)**.

## Capacidades Principales
* **SEV 1D (ASTM G57 / D6431)**: filtro digital exacto de O'Neill (1975) para Schlumberger e integración Bessel `J0` para Wenner, inversión por bloques (Levenberg-Marquardt) o suave Occam 1D, banda de equivalencia, cargabilidad IP opcional, buffer de modelos `M1–M5` y parámetros de **Dar Zarrouk** (`S, T, λ`).
* **Tomografía ERT 2D (ASTM D6431)**: vista multi-panel (seudosección observada/calculada + modelo invertido 2D + curva de convergencia RMS), regularización **Suave Occam (L2)** y **Robusta / Bloques (L1 IRLS)**, paletas geofísicas seleccionables, detección automática de zonas conductivas/resistivas y superposición de sondeos `.glogs`.
* **Refracción Sísmica (ASTM D5777)**: dromocronas directo/reverso, Tiempo de Intercepto, perfil 2D **GRM / Plus-Minus**, malla 2D `Vp(x, z)`, módulo dinámico `Ed` y clasificación de excavabilidad **Caterpillar (D8R–D11T / Voladura)**.
* **MASW / Perfil Sísmico `Vs30` (ASTM D7400 · NSR-10 A.2.4 · ASCE 7-22 · EC8)**: curva de dispersión Rayleigh, media armónica exacta `Vs30`, Perfil de Suelo `A–E`, factores interpolados `Fa` y `Fv`, periodo fundamental `T0` y módulo `Gmax`.
* **Entregables Corporativos**: 3 plantillas PDF (240 DPI) con vista previa en vivo, logos duales y 3 firmas, libro Excel de 5 hojas con fórmulas vivas (`=30/SUM(...)`), planos **AutoCAD `.DXF`** y rutina **AutoLISP `GEOPHYSDRAW.lsp`**.

## Instalación y Uso

```powershell
pip install git+https://github.com/benchlinelabs/Geophys.git
geophys-app
```

Pruebas automatizadas:

```powershell
python -m pytest -v
```

Compilar portable `.ZIP` e instalador Windows `Setup.exe`:

```powershell
python build_installer.py
```

## Licencia
Distribuido bajo licencia **MIT**. Consulta [LICENSE](LICENSE).
