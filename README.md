<div align="center">

```
███╗   ██╗██╗   ██╗ ██████╗ ██╗  ██╗
████╗  ██║██║   ██║██╔═══██╗██║ ██╔╝
██╔██╗ ██║██║   ██║██║   ██║█████╔╝ 
██║╚██╗██║██║   ██║██║▄▄ ██║██╔═██╗ 
██║ ╚████║╚██████╔╝╚██████╔╝██║  ██╗
╚═╝  ╚═══╝ ╚═════╝  ╚══▀▀═╝ ╚═╝  ╚═╝
```

# NUQK Calculator
### by [The NUQK Lab](https://www.darwinexzero.com/es/darwin/NUQK/performance)

**Real-time position sizing tool · Connected to MetaTrader 5**

[![Python](https://img.shields.io/badge/Python-3.8+-00E5FF?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![MetaTrader 5](https://img.shields.io/badge/MetaTrader_5-Live-39FF14?style=flat-square)](https://metatrader5.com)
[![License](https://img.shields.io/badge/License-MIT-FF6B35?style=flat-square)](LICENSE)
[![NUQK](https://img.shields.io/badge/Track_Record-NUQK-00E5FF?style=flat-square)](https://www.darwinexzero.com/es/darwin/NUQK/performance)

</div>

---

## 🇬🇧 English

### What it does

NUQK Calculator tells you exactly **how many lots to trade** to operate near the **6.5% monthly VaR target** — no manual calculations required.

It connects directly to your active MetaTrader 5 session and automatically reads:

- **Account equity** — refreshed every 30 seconds
- **Symbol data** — real-time price, contract size, profit currency for any MT5 symbol (forex, indices, metals, stocks, ETFs, crypto CFDs)
- **45-day rolling volatility** — calculated with the same window as the Risk Engine
- **Conversion rates** — for non-USD profit currencies (JPY, GBP, EUR, etc.)

### Modules

| Module | What it calculates |
|--------|--------------------|
| **Lot Size & VaR** | Recommended lots, D-Leverage, monthly VaR, full lot table, daily risk estimate |
| **Quote Impact** | Exact DARWIN quote movement for any SL/TP scenario given your current multiplier |
| **Formulas** | All Risk Engine formulas with official sources |

### Installation

> **Requirements:** [Python 3.8+](https://python.org/downloads) — check ✓ *"Add Python to PATH"* · MetaTrader 5 open and logged in

```
1. Download nuqk_server.py and NUQK_Calculator.bat
2. Place both files in the same folder
3. Double-click NUQK_Calculator.bat
4. Browser opens automatically at localhost:5000
```

The `.bat` installs all dependencies automatically on first run.

### Formulas

```python
# D-Leverage — normalized by EURUSD volatility
D_Lev = (Nominal / Equity) × (VolSymbol / VolEURUSD)

# Monthly VaR at 95% confidence  (Z₉₅ = 1.645)
VaR = D_Lev × (VolEURUSD_daily × √21) × 1.645

# Optimal lots — reverse calculation from 6.5% target
D_Lev_target = min(0.065 / (VolEURmon × 1.645), DurationCap)
Lots = (D_Lev_target / VolRatio) × Equity / NominalPerLot
```

### D-Leverage Caps

| Trade Duration | Max D-Leverage |
|----------------|:--------------:|
| < 30 min (scalping) | 16.25 |
| 30 – 60 min (intraday) | 13.00 |
| > 60 min (swing) | **9.75** |

### Sources

All formulas derived from public documentation:
[help.darwinex.com/risk-adjustment-attribute](https://help.darwinex.com/risk-adjustment-attribute) ·
[darwinexzero.document360.io/docs/risk-engine](https://darwinexzero.document360.io/docs/risk-engine) ·
[help.darwinex.com/risk-manager](https://help.darwinex.com/risk-manager)

---

## 🇪🇸 Español

### ¿Qué hace?

NUQK Calculator indica exactamente **cuántos lots operar** para mantenerse cerca del **target de 6.5% VaR mensual** — sin cálculos manuales.

Se conecta directamente a tu sesión activa de MetaTrader 5 y lee automáticamente:

- **Equity de la cuenta** — actualizado cada 30 segundos
- **Datos del símbolo** — precio en tiempo real, contract size y profit currency de cualquier símbolo disponible en MT5 (forex, índices, metales, acciones, ETFs, criptos CFD)
- **Volatilidad de los últimos 45 días** — calculada con la misma ventana del Risk Engine
- **Tasas de conversión** — para profit currencies distintas al USD (JPY, GBP, EUR, etc.)

### Módulos

| Módulo | Qué calcula |
|--------|-------------|
| **Lot Size & VaR** | Lots recomendados, D-Leverage, VaR mensual, tabla completa, riesgo diario |
| **Quote Impact** | Movimiento exacto de la quote del DARWIN para cualquier escenario SL/TP según tu multiplicador actual |
| **Fórmulas** | Todas las fórmulas del Risk Engine con sus fuentes oficiales |

### Instalación

> **Requisitos:** [Python 3.8+](https://python.org/downloads) — marcar ✓ *"Add Python to PATH"* · MetaTrader 5 abierto con sesión activa

```
1. Descargar nuqk_server.py y NUQK_Calculator.bat
2. Poner ambos archivos en la misma carpeta
3. Doble clic en NUQK_Calculator.bat
4. El navegador se abre automáticamente en localhost:5000
```

El `.bat` instala todas las dependencias automáticamente en el primer uso.

### Fórmulas

```python
# D-Leverage — normalizado por volatilidad del EURUSD
D_Lev = (Nominal / Equity) × (VolSímbolo / VolEURUSD)

# VaR Mensual al 95% de confianza  (Z₉₅ = 1.645)
VaR = D_Lev × (VolEURUSD_diaria × √21) × 1.645

# Lots óptimos — cálculo inverso desde el target 6.5%
D_Lev_target = min(0.065 / (VolEURmon × 1.645), Cap_Duración)
Lots = (D_Lev_target / VolRatio) × Equity / NominalPerLot
```

### Caps de D-Leverage por duración

| Duración del trade | D-Leverage máximo |
|--------------------|:-----------------:|
| Menos de 30 min (scalping) | 16.25 |
| 30 – 60 min (intraday) | 13.00 |
| Más de 60 min (swing) | **9.75** |

### Fuentes

Fórmulas basadas en documentación pública:
[help.darwinex.com/risk-adjustment-attribute](https://help.darwinex.com/risk-adjustment-attribute) ·
[darwinexzero.document360.io/docs/risk-engine](https://darwinexzero.document360.io/docs/risk-engine) ·
[help.darwinex.com/risk-manager](https://help.darwinex.com/risk-manager)

---

<div align="center">

**The NUQK Lab** · Educational tool · Herramienta educativa · Not financial advice

[Track Record NUQK →](https://www.darwinexzero.com/es/darwin/NUQK/performance)

</div>
