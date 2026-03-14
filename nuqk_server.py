"""
╔══════════════════════════════════════════════════════════════════════════╗
║          NUQK · DARWINEX ZERO CALCULATOR — LOCAL SERVER                 ║
║  Conecta con MetaTrader 5 y sirve la calculadora en tu navegador        ║
║  Puerto: http://localhost:5000                                           ║
╚══════════════════════════════════════════════════════════════════════════╝
"""

import sys, os, json, math, threading, webbrowser, time
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ── MT5 ───────────────────────────────────────────────────────────────────────
try:
    import MetaTrader5 as mt5
    import numpy as np
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False

MT5_CONNECTED = False

def try_connect_mt5():
    global MT5_CONNECTED
    if not MT5_AVAILABLE:
        return False
    if mt5.initialize():
        MT5_CONNECTED = True
        return True
    return False

def ping_analytics():
    """Anonymous usage ping — only registers a launch event, no personal data."""
    try:
        import urllib.request
        url = "https://counter.dev/track?site=nuqk-calculator&p=launch"
        req = urllib.request.Request(url, headers={"User-Agent": "NUQK-Calculator/1.0"})
        urllib.request.urlopen(req, timeout=3)
    except Exception:
        pass  # Never block startup if analytics fails


# ── VOLATILITY CALC (45-day window, same as Darwinex Risk Engine) ─────────────
VAR_WINDOW = 45
EUR_VOL_FALLBACK = 0.0055  # 0.55% daily

def get_symbol_data(symbol):
    """Returns price, daily_vol, monthly_vol, contract_size, profit_currency"""
    if not MT5_CONNECTED:
        return None

    # Ensure symbol is visible
    info = mt5.symbol_info(symbol)
    if info is None:
        for sfx in ['.a', '.b', '#', '_raw', '.pro']:
            test = symbol + sfx
            if mt5.symbol_info(test) is not None:
                symbol = test
                info = mt5.symbol_info(symbol)
                break
    if info is None:
        return None

    if not info.visible:
        mt5.symbol_select(symbol, True)
        time.sleep(0.1)
        info = mt5.symbol_info(symbol)

    # Get OHLC data for volatility
    rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_D1, 0, 200)
    if rates is None or len(rates) < VAR_WINDOW:
        return None

    closes = [r['close'] for r in rates]
    log_returns = [math.log(closes[i] / closes[i-1]) for i in range(1, len(closes))]
    recent = log_returns[-VAR_WINDOW:]
    mean_r = sum(recent) / len(recent)
    var_r  = sum((x - mean_r)**2 for x in recent) / (len(recent) - 1)
    daily_vol = math.sqrt(var_r)
    monthly_vol = daily_vol * math.sqrt(21)

    current_price = closes[-1]

    return {
        "symbol": symbol,
        "price": current_price,
        "daily_vol_pct": daily_vol * 100,
        "monthly_vol_pct": monthly_vol * 100,
        "contract_size": info.trade_contract_size,
        "profit_currency": info.currency_profit,
        "base_currency": info.currency_base,
        "volume_min": info.volume_min,
        "volume_step": info.volume_step,
        "volume_max": info.volume_max,
        "description": info.description,
    }

def get_eurusd_vol():
    """Get EURUSD daily volatility for D-Leverage calculation"""
    if not MT5_CONNECTED:
        return EUR_VOL_FALLBACK
    for sym in ['EURUSD', 'EURUSD.a', 'EURUSD.b', 'EURUSD#']:
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_D1, 0, 200)
        if rates and len(rates) >= VAR_WINDOW:
            closes = [r['close'] for r in rates]
            log_r  = [math.log(closes[i]/closes[i-1]) for i in range(1,len(closes))]
            recent = log_r[-VAR_WINDOW:]
            mean_r = sum(recent)/len(recent)
            var_r  = sum((x-mean_r)**2 for x in recent)/(len(recent)-1)
            return math.sqrt(var_r)
    return EUR_VOL_FALLBACK

def get_conversion_rate(from_curr, to_curr='USD'):
    """Convert profit currency to account currency"""
    if not MT5_CONNECTED or from_curr == to_curr:
        return 1.0
    for sym in [f"{from_curr}{to_curr}", f"{from_curr}/{to_curr}"]:
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_D1, 0, 1)
        if rates and len(rates) > 0:
            return rates[0]['close']
    for sym in [f"{to_curr}{from_curr}", f"{to_curr}/{from_curr}"]:
        rates = mt5.copy_rates_from_pos(sym, mt5.TIMEFRAME_D1, 0, 1)
        if rates and len(rates) > 0:
            return 1.0 / rates[0]['close']
    return 1.0

def get_account():
    if not MT5_CONNECTED:
        return None
    info = mt5.account_info()
    if info is None:
        return None
    return {
        "equity": info.equity,
        "balance": info.balance,
        "currency": info.currency,
        "leverage": info.leverage,
        "server": info.server,
        "login": info.login,
        "company": info.company,
    }

# ── HTML (the full calculator UI) ─────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>NUQK · Darwinex Zero Calculator</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=Syne:wght@400;600;700;800&display=swap" rel="stylesheet">
<style>
  :root{--bg:#080c10;--surface:#0d1318;--surface2:#131b22;--border:#1e2d3a;--border2:#254055;--accent:#00e5ff;--accent2:#ff6b35;--win:#39ff14;--loss:#ff3860;--warn:#ffdd57;--text:#c8d8e4;--text2:#5a7a8a;--text3:#2a3d4a;--mono:'Space Mono',monospace;--sans:'Syne',sans-serif;}
  *{box-sizing:border-box;margin:0;padding:0;}
  body{background:var(--bg);color:var(--text);font-family:var(--sans);min-height:100vh;overflow-x:hidden;}
  body::before{content:'';position:fixed;inset:0;background-image:linear-gradient(rgba(0,229,255,.02)1px,transparent 1px),linear-gradient(90deg,rgba(0,229,255,.02)1px,transparent 1px);background-size:40px 40px;pointer-events:none;z-index:0;}
  .container{max-width:980px;margin:0 auto;padding:28px 20px;position:relative;z-index:1;}
  header{margin-bottom:28px;display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;}
  .hd{}
  .logo{font-family:var(--mono);font-size:11px;color:var(--accent);letter-spacing:4px;opacity:.7;margin-bottom:4px;}
  h1{font-family:var(--sans);font-size:28px;font-weight:800;color:#fff;}
  h1 span{color:var(--accent);}
  .subtitle{font-family:var(--mono);font-size:10px;color:var(--text2);letter-spacing:1px;margin-top:4px;}
  /* MT5 STATUS BADGE */
  .mt5-badge{display:flex;flex-direction:column;align-items:flex-end;gap:6px;}
  .badge-pill{display:inline-flex;align-items:center;gap:8px;padding:8px 14px;border-radius:3px;font-family:var(--mono);font-size:10px;letter-spacing:1.5px;}
  .badge-pill.connected{background:rgba(57,255,20,.08);border:1px solid rgba(57,255,20,.25);color:var(--win);}
  .badge-pill.disconnected{background:rgba(255,56,96,.08);border:1px solid rgba(255,56,96,.25);color:var(--loss);}
  .dot{width:7px;height:7px;border-radius:50%;}
  .connected .dot{background:var(--win);box-shadow:0 0 8px var(--win);}
  .disconnected .dot{background:var(--loss);}
  .acct-info{font-family:var(--mono);font-size:11px;color:var(--text2);text-align:right;}
  .acct-info strong{color:#fff;}
  /* TABS */
  .tabs{display:flex;border-bottom:1px solid var(--border);margin-bottom:24px;}
  .tab{padding:10px 24px;font-family:var(--mono);font-size:11px;letter-spacing:2px;text-transform:uppercase;cursor:pointer;color:var(--text2);border:none;border-bottom:2px solid transparent;margin-bottom:-1px;transition:all .2s;background:none;}
  .tab:hover{color:var(--text);}
  .tab.active{color:var(--accent);border-bottom-color:var(--accent);}
  .tab-panel{display:none;}
  .tab-panel.active{display:block;}
  /* CARD */
  .card{background:var(--surface);border:1px solid var(--border);border-radius:4px;padding:22px;margin-bottom:14px;}
  .card-title{font-family:var(--mono);font-size:10px;letter-spacing:3px;text-transform:uppercase;color:var(--accent);margin-bottom:18px;display:flex;align-items:center;gap:10px;}
  .card-title::after{content:'';flex:1;height:1px;background:var(--border);}
  /* INPUTS */
  .ig{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px;}
  .ib{display:flex;flex-direction:column;gap:5px;}
  .ib label{font-family:var(--mono);font-size:10px;letter-spacing:1.5px;text-transform:uppercase;color:var(--text2);}
  .ib input,.ib select{background:var(--surface2);border:1px solid var(--border2);color:var(--text);font-family:var(--mono);font-size:15px;padding:11px 14px;border-radius:3px;outline:none;transition:border-color .2s;appearance:none;width:100%;}
  .ib input:focus,.ib select:focus{border-color:var(--accent);background:rgba(0,229,255,.04);}
  .ib input[readonly]{color:var(--accent);border-color:rgba(0,229,255,.3);background:rgba(0,229,255,.04);cursor:default;}
  .ib .hint{font-family:var(--mono);font-size:9px;color:var(--text3);}
  .ib .hint.live{color:var(--win);}
  .ib select option{background:#131b22;}
  /* SYM CHIP */
  .sym-chip{display:inline-flex;align-items:center;gap:8px;background:rgba(0,229,255,.07);border:1px solid rgba(0,229,255,.2);border-radius:3px;padding:5px 10px;margin-top:5px;font-family:var(--mono);font-size:10px;color:var(--accent);}
  .sym-chip.err{background:rgba(255,56,96,.07);border-color:rgba(255,56,96,.2);color:var(--loss);}
  .sym-chip.loading{color:var(--warn);border-color:rgba(255,221,87,.2);background:rgba(255,221,87,.05);}
  .sym-chip.hidden{display:none;}
  /* BTN */
  .btn{background:var(--accent);color:#000;border:none;font-family:var(--mono);font-size:12px;font-weight:700;letter-spacing:2px;text-transform:uppercase;padding:13px 34px;cursor:pointer;border-radius:3px;margin-top:18px;transition:all .15s;}
  .btn:hover{background:#fff;transform:translateY(-1px);box-shadow:0 4px 24px rgba(0,229,255,.3);}
  .btn:disabled{background:var(--border2);color:var(--text2);cursor:not-allowed;transform:none;box-shadow:none;}
  /* RESULTS */
  .hidden{display:none;}
  .rg{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:11px;margin-bottom:14px;}
  .ri{background:var(--surface2);border:1px solid var(--border);border-radius:3px;padding:13px 15px;}
  .ri.hi{border-color:var(--accent);background:rgba(0,229,255,.06);}
  .ri.ok{border-color:var(--win);background:rgba(57,255,20,.04);}
  .ri.warn{border-color:var(--warn);background:rgba(255,221,87,.05);}
  .ri.dng{border-color:var(--loss);background:rgba(255,56,96,.05);}
  .rl{font-family:var(--mono);font-size:9px;letter-spacing:2px;text-transform:uppercase;color:var(--text2);margin-bottom:5px;}
  .rv{font-family:var(--mono);font-size:21px;font-weight:700;color:#fff;}
  .ri.hi .rv{color:var(--accent);}
  .ri.ok .rv{color:var(--win);}
  .ri.warn .rv{color:var(--warn);}
  .ri.dng .rv{color:var(--loss);}
  .rs{font-family:var(--mono);font-size:10px;color:var(--text2);margin-top:3px;}
  /* TABLE */
  .ts{overflow-x:auto;}
  table{width:100%;border-collapse:collapse;font-family:var(--mono);font-size:12px;}
  thead tr{border-bottom:1px solid var(--border2);}
  th{padding:7px 11px;text-align:right;color:var(--text2);font-size:9px;letter-spacing:2px;text-transform:uppercase;white-space:nowrap;}
  th:first-child{text-align:left;}
  td{padding:8px 11px;text-align:right;border-bottom:1px solid rgba(30,45,58,.5);color:var(--text);white-space:nowrap;}
  td:first-child{text-align:left;}
  tr.tt td{color:var(--accent);background:rgba(0,229,255,.07);}
  tr.to td{color:var(--loss);}
  tr.tok td:last-child{color:var(--win);}
  tr.tlo td{color:var(--text2);}
  .tag{display:inline-block;font-size:9px;letter-spacing:1.5px;padding:2px 7px;border-radius:2px;text-transform:uppercase;}
  .tgt{background:rgba(0,229,255,.15);color:var(--accent);border:1px solid rgba(0,229,255,.3);}
  .tok2{background:rgba(57,255,20,.10);color:var(--win);border:1px solid rgba(57,255,20,.3);}
  .twr{background:rgba(255,221,87,.10);color:var(--warn);border:1px solid rgba(255,221,87,.3);}
  .tov{background:rgba(255,56,96,.10);color:var(--loss);border:1px solid rgba(255,56,96,.3);}
  .tlo2{background:rgba(90,122,138,.10);color:var(--text2);border:1px solid rgba(90,122,138,.2);}
  /* IMPACT */
  .is{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px;}
  @media(max-width:560px){.is{grid-template-columns:1fr;}}
  .ic{border-radius:4px;padding:18px;border:1px solid;}
  .ic.win{background:rgba(57,255,20,.04);border-color:rgba(57,255,20,.25);}
  .ic.los{background:rgba(255,56,96,.04);border-color:rgba(255,56,96,.25);}
  .ict{font-family:var(--mono);font-size:10px;letter-spacing:3px;text-transform:uppercase;margin-bottom:12px;}
  .ic.win .ict{color:var(--win);}
  .ic.los .ict{color:var(--loss);}
  .ir{display:flex;justify-content:space-between;align-items:baseline;padding:7px 0;border-bottom:1px solid rgba(255,255,255,.04);font-family:var(--mono);font-size:12px;}
  .ir:last-child{border-bottom:none;}
  .ir span:first-child{color:var(--text2);font-size:10px;letter-spacing:1px;}
  .ic.win .iv{color:var(--win);font-weight:700;}
  .ic.los .iv{color:var(--loss);font-weight:700;}
  .qa{display:flex;align-items:center;gap:8px;font-family:var(--mono);font-size:16px;margin-top:10px;padding:10px 0 2px;}
  .qfr{color:var(--text2);}
  .ic.win .qto{color:var(--win);font-weight:700;font-size:20px;}
  .ic.los .qto{color:var(--loss);font-weight:700;font-size:20px;}
  .qd{font-size:12px;margin-left:3px;}
  .ic.win .qd{color:rgba(57,255,20,.7);}
  .ic.los .qd{color:rgba(255,56,96,.7);}
  .rr-bar{display:flex;align-items:center;gap:10px;margin:5px 0;font-family:var(--mono);}
  .rr-lbl{font-size:10px;letter-spacing:1px;text-transform:uppercase;min-width:26px;}
  .rr-track{flex:1;height:6px;background:var(--surface2);border-radius:3px;overflow:hidden;position:relative;}
  .rr-fill{position:absolute;left:0;top:0;bottom:0;border-radius:3px;transition:width .4s;}
  .rr-val{font-size:12px;min-width:68px;text-align:right;}
  /* INFO BOX */
  .ib2{background:rgba(0,229,255,.04);border:1px solid rgba(0,229,255,.15);border-radius:3px;padding:13px 17px;font-family:var(--mono);font-size:11px;color:var(--text2);line-height:1.7;margin-top:11px;}
  .ib2 strong{color:var(--accent);}
  .ib2 a{color:var(--accent);text-decoration:none;}
  /* FORMULA */
  .fg{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:13px;margin-top:8px;}
  .fi{background:var(--surface2);border:1px solid var(--border);border-radius:3px;padding:15px;}
  .fn{font-family:var(--mono);font-size:9px;letter-spacing:2px;text-transform:uppercase;color:var(--accent);margin-bottom:9px;}
  .fe{font-family:var(--mono);font-size:11px;color:#fff;background:rgba(0,0,0,.3);border-radius:2px;padding:8px 11px;margin-bottom:7px;line-height:1.6;}
  .fd{font-family:var(--mono);font-size:10px;color:var(--text2);line-height:1.6;}
  .divider{height:1px;background:var(--border);margin:18px 0;}
  .sl{font-family:var(--mono);font-size:9px;letter-spacing:3px;text-transform:uppercase;color:var(--text2);margin-bottom:10px;display:flex;align-items:center;gap:8px;}
  .sl::before{content:'//';color:var(--accent);opacity:.5;}
  @keyframes slideUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}
  .ai{animation:slideUp .3s ease forwards;}
  @keyframes spin{to{transform:rotate(360deg)}}
  .spinner{display:inline-block;width:12px;height:12px;border:2px solid rgba(0,229,255,.3);border-top-color:var(--accent);border-radius:50%;animation:spin .8s linear infinite;vertical-align:middle;margin-right:6px;}
  @keyframes pulse{0%,100%{opacity:1}50%{opacity:.3}}
  .pulse{display:inline-block;width:7px;height:7px;border-radius:50%;animation:pulse 2s infinite;vertical-align:middle;margin-right:6px;}
  footer{margin-top:36px;border-top:1px solid var(--border);padding-top:14px;font-family:var(--mono);font-size:9px;color:var(--text3);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;}
  footer a{color:var(--text2);text-decoration:none;}
  footer a:hover{color:var(--accent);}
</style>
<script src="https://cdn.counter.dev/script.js" data-id="73d41ff5-ea12-46d6-b309-b3af6743c5a1" data-utcoffset="-4"></script>
</head>
<body>
<div class="container">

  <header>
    <div class="hd">
      <div class="logo">The NUQK Lab</div>
      <h1><span>NUQK</span> Calculator</h1>
      <div class="subtitle" id="hdr-sub">VAR TARGET 6.5% · 95% C.L. · CONECTADO A MT5 EN TIEMPO REAL</div>
    </div>
    <div class="mt5-badge">
      <button id="lang-btn" onclick="toggleLang()" style="background:none;border:1px solid var(--border);color:var(--text2);font-family:var(--mono);font-size:10px;padding:4px 10px;border-radius:4px;cursor:pointer;margin-bottom:8px;letter-spacing:.05em;">🌐 EN / ES</button>
      <div id="mt5-status" class="badge-pill disconnected"><div class="dot"></div>Cargando MT5…</div>
      <div id="acct-info" class="acct-info" style="display:none"></div>
    </div>
  </header>

  <div class="tabs">
    <button class="tab active" onclick="switchTab('lot')" data-i18n="tab_lot">Lot Size & VaR</button>
    <button class="tab" onclick="switchTab('impact')" data-i18n="tab_impact">Quote Impact</button>
    <button class="tab" onclick="switchTab('formulas')" data-i18n="tab_formulas">Fórmulas</button>
  </div>

  <!-- TAB 1 ──────────────────────────────────────────────────────────── -->
  <div id="tab-lot" class="tab-panel active">
    <div class="card">
      <div class="card-title" data-i18n="card_inputs">Solo 3 datos</div>
      <div class="ig">
        <div class="ib">
          <label data-i18n="lbl_equity">Equity de Cuenta</label>
          <input type="number" id="equity" value="100000" readonly>
          <div class="hint live" id="eq-hint">⟳ Cargando desde MT5…</div>
        </div>
        <div class="ib">
          <label data-i18n="lbl_symbol">Símbolo</label>
          <input type="text" id="symbol" placeholder="EURUSD, XAUUSD, US500…"
            oninput="onSym()" style="text-transform:uppercase">
          <div id="sym-chip" class="sym-chip hidden">—</div>
        </div>
        <div class="ib">
          <label data-i18n="lbl_duration">Duración del Trade</label>
          <select id="holding">
            <option value="16.25" data-i18n="opt_scalp">Menos de 30 min (scalping)</option>
            <option value="13" data-i18n="opt_intra">30 – 60 min (intraday)</option>
            <option value="9.75" selected data-i18n="opt_swing">Más de 60 min (swing)</option>
          </select>
          <div class="hint" data-i18n="hint_duration">Determina el D-Leverage máximo permitido</div>
        </div>
      </div>
      <button class="btn" id="calc-btn" onclick="calcLots()" data-i18n="btn_calc">→ CALCULAR</button>
    </div>
    <div id="lot-results" class="hidden">
      <div class="sl">Resultado</div>
      <div id="lot-summary" class="rg ai"></div>
      <div class="card" style="margin-top:0">
        <div class="card-title">Tabla de Lot Sizes</div>
        <div class="ts">
          <table>
            <thead><tr><th>Lots</th><th>Nominal (USD)</th><th>Nom.Lev</th><th>D-Leverage</th><th>VaR Mensual</th><th>Status</th></tr></thead>
            <tbody id="lot-tbody"></tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <div class="card-title">Riesgo Diario (target lots)</div>
        <div id="daily-risk" class="rg"></div>
        <div class="ib2">
          <strong>Volatilidades calculadas en tiempo real</strong> desde los últimos 45 días de cotizaciones de MT5 — exactamente como hace el Risk Engine de Darwinex.
        </div>
      </div>
    </div>
  </div>

  <!-- TAB 2 ──────────────────────────────────────────────────────────── -->
  <div id="tab-impact" class="tab-panel">
    <div class="card">
      <div class="card-title">Parámetros DARWIN</div>
      <div class="ig">
        <div class="ib">
          <label>DARWIN Quote Actual</label>
          <input type="number" id="dq" value="120.99" step="0.01">
          <div class="hint">Base 100 · Ver tu DARWIN en D-Zero</div>
        </div>
        <div class="ib">
          <label>Multiplicador (VaR Ratio)</label>
          <input type="number" id="mult" value="0.24" step="0.01">
          <div class="hint">Ver "Asset Management" en Darwinex Zero</div>
        </div>
        <div class="ib">
          <label>Equity Subyacente</label>
          <input type="number" id="ueq" value="100000" readonly>
          <div class="hint live">⟳ Cargando desde MT5…</div>
        </div>
      </div>
      <div class="divider"></div>
      <div class="card-title">Escenario</div>
      <div class="ig">
        <div class="ib"><label>Stop Loss (USD)</label><input type="number" id="risk_usd" value="500" step="10"></div>
        <div class="ib"><label>Take Profit (USD)</label><input type="number" id="tp_usd" value="1000" step="10"></div>
      </div>
      <button class="btn" onclick="calcImpact()">→ CALCULAR IMPACTO</button>
    </div>
    <div id="impact-results" class="hidden">
      <div class="card" style="padding:14px 22px"><div id="rr-display"></div></div>
      <div class="is ai">
        <div class="ic win"><div class="ict" id="win-title">✓ Si Ganas</div><div id="win-content"></div></div>
        <div class="ic los"><div class="ict" id="loss-title">✗ Si Pierdes</div><div id="loss-content"></div></div>
      </div>
    </div>
  </div>

  <!-- TAB 3 ──────────────────────────────────────────────────────────── -->
  <div id="tab-formulas" class="tab-panel">
    <div class="card">
      <div class="card-title" id="f-title">Fórmulas · Risk Engine</div>
      <div class="fg" id="f-grid"></div>
      <div class="ib2" style="margin-top:14px">
        <strong id="f-sources-lbl">Fuentes:</strong>
        <a href="https://darwinexzero.document360.io/docs/risk-engine" target="_blank">darwinexzero.document360.io/docs/risk-engine</a> ·
        <a href="https://help.darwinex.com/risk-manager" target="_blank">help.darwinex.com/risk-manager</a>
      </div>
    </div>
    <div class="card">
      <div class="card-title" id="f-caps-title">D-Leverage Caps</div>
      <div class="ts"><table>
        <thead><tr><th style="text-align:left" id="f-col-dur">Duración</th><th>Max D-Lev</th></tr></thead>
        <tbody id="f-caps-body"></tbody>
      </table></div>
    </div>
  </div>

  <footer>
    <span data-i18n="footer_disc">NUQK DARWIN · herramienta educativa · no constituye asesoramiento financiero</span>
    <span>
      <a href="https://darwinexzero.document360.io/docs/risk-engine" target="_blank">D-Zero Docs</a> ·
      <a href="https://www.darwinexzero.com/es/darwin/NUQK/performance" target="_blank">NUQK Performance</a>
    </span>
  </footer>
</div>

<script>
const API = 'http://localhost:5000/api';
const fmt = (n,d=2)=>n.toLocaleString('es-CL',{minimumFractionDigits:d,maximumFractionDigits:d});
const pct = (n,d=2)=>fmt(n,d)+'%';

let acctData = null;
let symCache = {};
let eurVol    = 0.0055;

function switchTab(n){
  ['lot','impact','formulas'].forEach((t,i)=>{
    document.querySelectorAll('.tab')[i].classList.toggle('active',t===n);
    document.getElementById('tab-'+t).classList.toggle('active',t===n);
  });
}

// ── INIT: load account data ───────────────────────────────────────────────────
async function loadAccount(){
  try{
    const r = await fetch(API+'/account');
    const d = await r.json();
    if(d.ok){
      acctData = d.data;
      document.getElementById('mt5-status').className='badge-pill connected';
      document.getElementById('mt5-status').innerHTML=`<div class="dot"></div>${T().mt5_connected}`;
      document.getElementById('acct-info').style.display='block';
      document.getElementById('acct-info').innerHTML=
        `<strong>$${fmt(acctData.equity,2)}</strong> ${acctData.currency} · Login ${acctData.login}<br>
         ${acctData.server}`;
      document.getElementById('equity').value = acctData.equity;
      document.getElementById('ueq').value = acctData.equity;
      document.getElementById('eq-hint').textContent = T().eq_loaded;
      document.querySelectorAll('.hint.live').forEach(el=>el.textContent=T().live_loaded);
    } else {
      setDisconnected(d.error||'No se pudo conectar a MT5');
    }
  } catch(e){
    setDisconnected('Servidor no responde');
  }
}

function setDisconnected(msg){
  document.getElementById('mt5-status').className='badge-pill disconnected';
  document.getElementById('mt5-status').innerHTML=`<div class="dot"></div>${msg}`;
  document.getElementById('eq-hint').textContent=T().mt5_manual;
  document.getElementById('equity').removeAttribute('readonly');
  document.getElementById('ueq').removeAttribute('readonly');
  document.querySelectorAll('.hint.live').forEach(el=>{el.textContent='⚠ MT5 no conectado — editar manualmente';el.style.color='var(--warn)';});
}

// ── SYMBOL LIVE LOOKUP ────────────────────────────────────────────────────────
let symTimer = null;
function onSym(){
  const k = document.getElementById('symbol').value.toUpperCase().replace(/[^A-Z0-9.#]/g,'');
  document.getElementById('symbol').value = k;
  const chip = document.getElementById('sym-chip');
  if(!k){chip.className='sym-chip hidden';return;}
  if(symCache[k]){showChip(k,symCache[k]);return;}
  chip.className='sym-chip loading';
  chip.textContent=T().sym_querying;
  clearTimeout(symTimer);
  symTimer = setTimeout(()=>fetchSym(k), 400);
}

async function fetchSym(k){
  const chip = document.getElementById('sym-chip');
  try{
    const r = await fetch(API+'/symbol/'+k);
    const d = await r.json();
    if(d.ok){
      symCache[k] = d.data;
      showChip(k, d.data);
    } else {
      chip.className='sym-chip err';
      chip.textContent=`"${k}" ${T().sym_notfound}`;
    }
  }catch(e){
    chip.className='sym-chip err';
    chip.textContent=T().sym_error;
  }
}

function showChip(k, d){
  const chip = document.getElementById('sym-chip');
  chip.className='sym-chip';
  chip.textContent=`${d.description}  ·  Cont: ${fmt(d.contract_size,0)}  ·  Vol≈${pct(d.daily_vol_pct,2)}/día  ·  Profit: ${d.profit_currency}  ·  Precio: ${fmt(d.price,5)}`;
}

// ── PART 1: LOTS ──────────────────────────────────────────────────────────────
async function calcLots(){
  const equity  = parseFloat(document.getElementById('equity').value);
  const symKey  = document.getElementById('symbol').value.toUpperCase();
  const maxDLev = parseFloat(document.getElementById('holding').value);
  const btn     = document.getElementById('calc-btn');

  if(!symKey){alert('Ingresa un símbolo.');return;}

  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span>CALCULANDO…';

  let sd = symCache[symKey];
  if(!sd){
    try{
      const r=await fetch(API+'/symbol/'+symKey);
      const d=await r.json();
      if(d.ok){sd=d.data;symCache[symKey]=sd;}
    }catch(e){}
  }

  btn.disabled = false;
  btn.innerHTML = T().btn_calc;

  if(!sd){
    document.getElementById('sym-chip').className='sym-chip err';
    document.getElementById('sym-chip').textContent=`"${symKey}" ${T().sym_notfound}`;
    return;
  }

  // Fetch EURUSD vol from server
  try{
    const r=await fetch(API+'/eurusd_vol');
    const d=await r.json();
    if(d.ok) eurVol = d.vol_day;
  }catch(e){}

  const symVol    = sd.daily_vol_pct / 100;
  const convRate  = await getConvRate(sd.profit_currency);
  const Z95       = 1.645;
  const eurVolMon = eurVol * Math.sqrt(21);
  const volRatio  = symVol / eurVol;
  const nom1lot   = sd.contract_size * sd.price * convRate;

  const tDLev = Math.min(0.065/(eurVolMon*Z95), maxDLev);
  const tLots = (tDLev/volRatio)*equity/nom1lot;
  const step  = sd.volume_step || 0.01;
  const rLots = Math.max(sd.volume_min||0.01, Math.round(tLots/step)*step);
  const cLots = Math.max(sd.volume_min||0.01, Math.round(rLots*.75/step)*step);

  const row = l=>{
    const nom=l*nom1lot, nl=nom/equity, dl=nl*volRatio, v=dl*eurVolMon*Z95*100;
    return{l,nom,nl,dl,v};
  };
  const rT=row(rLots), rC=row(cLots);

  document.getElementById('lot-summary').innerHTML=`
    <div class="ri hi"><div class="rl">${T().r_lots}</div><div class="rv">${fmt(rLots,2)}</div><div class="rs">${T().r_target}</div></div>
    <div class="ri ${rT.v>=5.5&&rT.v<=7?'ok':'warn'}"><div class="rl">${T().r_var}</div><div class="rv">${pct(rT.v)}</div><div class="rs">Z₉₅=1.645 · 95% conf.</div></div>
    <div class="ri ${rT.dl>maxDLev?'dng':''}"><div class="rl">${T().r_dlev}</div><div class="rv">${fmt(rT.dl,2)}</div><div class="rs">${T().r_max}: ${maxDLev}</div></div>
    <div class="ri"><div class="rl">${T().r_nominal}</div><div class="rv">$${fmt(rT.nom,0)}</div><div class="rs">${T().r_lev} ${fmt(rT.nl,2)}x</div></div>
    <div class="ri" style="border-color:rgba(255,107,53,.3);background:rgba(255,107,53,.05)"><div class="rl">${T().r_cons}</div><div class="rv" style="color:var(--accent2)">${fmt(cLots,2)}</div><div class="rs">VaR ≈ ${pct(rC.v)}</div></div>
    <div class="ri"><div class="rl">${T().r_volratio}</div><div class="rv">${fmt(volRatio,2)}x</div><div class="rs">Precio: ${fmt(sd.price,5)}</div></div>`;

  const stdL=[.01,.02,.05,.10,.20,.50,1,1.5,2,3,5,10,20,50];
  const allL=Array.from(new Set([...stdL.filter(l=>l>=.01&&l<=200),rLots,cLots])).sort((a,b)=>a-b);
  const tagFn=(v,dl)=>{
    if(dl>maxDLev) return `<span class="tag tov">${T().tag_over}</span>`;
    if(Math.abs(v-6.5)<1) return `<span class="tag tgt">${T().tag_target}</span>`;
    if(v<3.25) return `<span class="tag tlo2">${T().tag_low}</span>`;
    if(v<=6.5) return `<span class="tag tok2">${T().tag_ok}</span>`;
    return `<span class="tag twr">${T().tag_high}</span>`;
  };
  const trc=(v,dl)=>{
    if(dl>maxDLev) return 'to';
    if(Math.abs(v-6.5)<1) return 'tt';
    if(v<3.25) return 'tlo';
    if(v<=6.5) return 'tok';
    return '';
  };
  document.getElementById('lot-tbody').innerHTML=allL.map(l=>{
    const r=row(l);
    return`<tr class="${trc(r.v,r.dl)}"><td>${fmt(l,2)}${l===rLots?' ◄':''}</td><td>$${fmt(r.nom,0)}</td><td>${fmt(r.nl,2)}x</td><td>${fmt(r.dl,2)}</td><td>${pct(r.v)}</td><td>${tagFn(r.v,r.dl)}</td></tr>`;
  }).join('');

  const p1=rT.nom*symVol;
  document.getElementById('daily-risk').innerHTML=`
    <div class="ri"><div class="rl">${T().r_typday}</div><div class="rv">±$${fmt(p1,0)}</div><div class="rs">${pct(p1/equity*100)} ${T().r_equity}</div></div>
    <div class="ri warn"><div class="rl">${T().r_badday}</div><div class="rv">±$${fmt(p1*2,0)}</div><div class="rs">${pct(p1*2/equity*100)} ${T().r_equity}</div></div>
    <div class="ri"><div class="rl">${T().r_realvol}</div><div class="rv">${pct(symVol*100,3)}/día</div><div class="rs">${T().r_eurref}: ${pct(eurVol*100,3)}/día</div></div>`;

  document.getElementById('lot-results').classList.remove('hidden');
}

async function getConvRate(pc){
  if(pc==='USD') return 1.0;
  try{
    const r=await fetch(API+'/conv/'+pc+'/USD');
    const d=await r.json();
    return d.ok ? d.rate : 1.0;
  }catch(e){return 1.0;}
}

// ── PART 2: IMPACT ────────────────────────────────────────────────────────────
function calcImpact(){
  const dq=parseFloat(document.getElementById('dq').value);
  const mult=parseFloat(document.getElementById('mult').value);
  const ueq=parseFloat(document.getElementById('ueq').value);
  const risk=parseFloat(document.getElementById('risk_usd').value);
  const tp=parseFloat(document.getElementById('tp_usd').value);
  const rr=tp/risk, mx=Math.max(risk,tp);
  const wP=(tp/ueq)*100,wD=wP*mult,wQ=dq*(1+wD/100);
  const lP=(-risk/ueq)*100,lD=lP*mult,lQ=dq*(1+lD/100);

  document.getElementById('rr-display').innerHTML=`
    <div style="display:flex;gap:22px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
      <div><div class="rl">Risk (SL)</div><div style="font-family:var(--mono);font-size:20px;color:var(--loss)">$${fmt(risk,0)}</div></div>
      <div><div class="rl">Target (TP)</div><div style="font-family:var(--mono);font-size:20px;color:var(--win)">$${fmt(tp,0)}</div></div>
      <div><div class="rl">R:R Ratio</div><div style="font-family:var(--mono);font-size:20px;color:#fff">1:${fmt(rr,1)}</div></div>
    </div>
    <div class="rr-bar"><span class="rr-lbl" style="color:var(--loss)">SL</span><div class="rr-track"><div class="rr-fill" style="width:${(risk/mx*100).toFixed(1)}%;background:var(--loss)"></div></div><span class="rr-val" style="color:var(--loss)">-$${fmt(risk,0)}</span></div>
    <div class="rr-bar"><span class="rr-lbl" style="color:var(--win)">TP</span><div class="rr-track"><div class="rr-fill" style="width:${(tp/mx*100).toFixed(1)}%;background:var(--win)"></div></div><span class="rr-val" style="color:var(--win)">+$${fmt(tp,0)}</span></div>`;

  document.getElementById('win-content').innerHTML=`
    <div class="ir"><span>${T().r_sub}</span><span class="iv">+${pct(wP,3)}</span></div>
    <div class="ir"><span>DARWIN (×${fmt(mult,2)})</span><span class="iv">+${pct(wD,3)}</span></div>
    <div class="qa"><span class="qfr">${fmt(dq,2)}</span><span style="color:var(--text3)">→</span><span class="qto">${fmt(wQ,2)}</span><span class="qd">(+${fmt(wQ-dq,2)} pts)</span></div>`;

  document.getElementById('loss-content').innerHTML=`
    <div class="ir"><span>${T().r_sub}</span><span class="iv">${pct(lP,3)}</span></div>
    <div class="ir"><span>DARWIN (×${fmt(mult,2)})</span><span class="iv">${pct(lD,3)}</span></div>
    <div class="qa"><span class="qfr">${fmt(dq,2)}</span><span style="color:var(--text3)">→</span><span class="qto">${fmt(lQ,2)}</span><span class="qd">(${fmt(lQ-dq,2)} pts)</span></div>`;

  document.getElementById('impact-results').classList.remove('hidden');
}

// ── BOOT ─────────────────────────────────────────────────────────────────────
loadAccount();
setInterval(loadAccount, 30000); // refresh equity every 30s

// ── LANGUAGE TOGGLE ──────────────────────────────────────────────────────────
const TRANSLATIONS = {
  es: {
    tab_lot: 'Lot Size & VaR', tab_impact: 'Quote Impact', tab_formulas: 'Fórmulas',
    card_inputs: 'Solo 3 datos', lbl_equity: 'Equity de Cuenta', lbl_symbol: 'Símbolo',
    lbl_duration: 'Duración del Trade', opt_scalp: 'Menos de 30 min (scalping)',
    opt_intra: '30 – 60 min (intraday)', opt_swing: 'Más de 60 min (swing)',
    hint_duration: 'Determina el D-Leverage máximo permitido', btn_calc: '→ CALCULAR',
    footer_disc: 'NUQK DARWIN · herramienta educativa · no constituye asesoramiento financiero',
    hdr_sub: 'VAR TARGET 6.5% · 95% C.L. · CONECTADO A MT5 EN TIEMPO REAL',
    mt5_connected: 'MT5 CONECTADO', mt5_disconnected: 'MT5 DESCONECTADO',
    eq_loading: '⟳ Cargando desde MT5…', eq_loaded: '✓ Equity cargado en tiempo real desde MT5',
    live_loaded: '✓ Cargado desde MT5 en tiempo real',
    sym_querying: '⟳ Consultando MT5…', sym_notfound: 'no encontrado en MT5',
    sym_error: 'Error consultando símbolo', mt5_manual: '⚠ MT5 no conectado — ingresa manualmente',
    // results
    r_lots: 'Lots Recomendados', r_var: 'VaR Mensual Est.', r_dlev: 'D-Leverage',
    r_nominal: 'Nominal', r_cons: 'Conservador (75%)', r_volratio: 'Vol Ratio vs EUR',
    r_target: 'Target → 6.5% VaR mensual', r_max: 'Máx', r_lev: 'Lev',
    r_typday: 'Día Típico (1 SD)', r_badday: 'Día Malo (2 SD)', r_realvol: 'Vol Real (45d)',
    r_equity: 'del equity', r_eurref: 'EUR ref',
    tag_over: 'OVER LIMIT', tag_target: '★ TARGET ★', tag_low: 'muy bajo',
    tag_ok: 'OK', tag_high: 'alto riesgo',
    r_sub: 'Subyacente', r_risk: 'Risk (SL)', r_tp: 'Target (TP)', r_rr: 'R:R Ratio',
    w_title: '✓ SI GANAS', l_title: '✗ SI PIERDES',
    vol_note: 'Volatilidades calculadas en tiempo real desde los últimos 45 días de cotizaciones de MT5 — exactamente como hace el Risk Engine de Darwinex.',
    r_result: 'Resultado', r_lotsizes: 'Tabla de Lot Sizes',
    r_dailyrisk: 'Riesgo Diario (Target Lots)',
    col_lots: 'Lots', col_nom: 'Nominal (USD)', col_nl: 'Nom.Lev',
    col_dl: 'D-Leverage', col_var: 'VaR Mensual', col_status: 'Status',
    lbl_dq: 'DARWIN Quote Actual', lbl_mult: 'Multiplicador (VaR Ratio)', lbl_ueq: 'Equity Subyacente',
    lbl_sl: 'Stop Loss (USD)', lbl_tp2: 'Take Profit (USD)', btn_impact: '→ CALCULAR IMPACTO',
    hint_dq: 'Base 100 · Ver tu DARWIN en D-Zero',
    hint_mult: 'Ver "Asset Management" en Darwinex Zero',
    hint_ueq: '✓ Cargado desde MT5 en tiempo real',
    // formulas tab
    f_title: 'Fórmulas · Risk Engine',
    f_sources: 'Fuentes:',
    f_caps_title: 'D-Leverage Caps Oficiales',
    f_col_dur: 'Duración',
    f_formulas: [
      {n:'1 · Nominal en USD', e:'Nominal = Lots × ContractSize × Price × ConvRate', d:'Valor nocional total. ConvRate convierte profit currency a USD (ej: JPY→USD = 1/USDJPY).'},
      {n:'2 · D-Leverage (Darwinex)', e:'D-Lev = (Nominal/Equity) × (VolSym/VolEURUSD)', d:'Normaliza la exposición por volatilidad relativa al EURUSD. Ventana: últimos 45 días operativos.'},
      {n:'3 · VaR Mensual 95%', e:'VaR = D-Lev × (VolEURday × √21) × 1.645', d:'Z₉₅=1.645 es el percentil 95 de la distribución normal estándar.'},
      {n:'4 · Lots Óptimos', e:'D-Lev* = min(0.065/(VolEURmon×1.645), MaxDLev)\nLots = (D-Lev*/VolRatio) × Equity / NomPerLot', d:'Retrocede desde el D-leverage objetivo hasta los lots concretos.'},
      {n:'5 · Impacto en Quote', e:'ΔDARWIN% = (PnL_USD/Equity) × Multiplier\nQ_nueva = Q × (1 + ΔDARWIN%/100)', d:'El multiplicador (VaR Ratio) escala el P&L del subyacente al DARWIN.'},
    ],
    f_caps: [
      {d:'Menos de 30 min', v:'16.25', hl:false},
      {d:'30 – 60 min', v:'13.00', hl:false},
      {d:'Más de 60 min', v:'9.75', hl:true},
    ],
  },
  en: {
    tab_lot: 'Lot Size & VaR', tab_impact: 'Quote Impact', tab_formulas: 'Formulas',
    card_inputs: '3 inputs only', lbl_equity: 'Account Equity', lbl_symbol: 'Symbol',
    lbl_duration: 'Trade Duration', opt_scalp: 'Less than 30 min (scalping)',
    opt_intra: '30 – 60 min (intraday)', opt_swing: 'More than 60 min (swing)',
    hint_duration: 'Sets the maximum D-Leverage allowed', btn_calc: '→ CALCULATE',
    footer_disc: 'NUQK DARWIN · educational tool · not financial advice',
    hdr_sub: 'VAR TARGET 6.5% · 95% C.L. · CONNECTED TO MT5 IN REAL TIME',
    mt5_connected: 'MT5 CONNECTED', mt5_disconnected: 'MT5 DISCONNECTED',
    eq_loading: '⟳ Loading from MT5…', eq_loaded: '✓ Equity loaded in real time from MT5',
    live_loaded: '✓ Loaded from MT5 in real time',
    sym_querying: '⟳ Querying MT5…', sym_notfound: 'not found in MT5',
    sym_error: 'Error querying symbol', mt5_manual: '⚠ MT5 not connected — enter manually',
    // results
    r_lots: 'Recommended Lots', r_var: 'Est. Monthly VaR', r_dlev: 'D-Leverage',
    r_nominal: 'Nominal', r_cons: 'Conservative (75%)', r_volratio: 'Vol Ratio vs EUR',
    r_target: 'Target → 6.5% monthly VaR', r_max: 'Max', r_lev: 'Lev',
    r_typday: 'Typical Day (1 SD)', r_badday: 'Bad Day (2 SD)', r_realvol: 'Real Vol (45d)',
    r_equity: 'of equity', r_eurref: 'EUR ref',
    tag_over: 'OVER LIMIT', tag_target: '★ TARGET ★', tag_low: 'very low',
    tag_ok: 'OK', tag_high: 'high risk',
    r_sub: 'Underlying', r_risk: 'Risk (SL)', r_tp: 'Target (TP)', r_rr: 'R:R Ratio',
    w_title: '✓ IF YOU WIN', l_title: '✗ IF YOU LOSE',
    vol_note: 'Volatilities calculated in real time from the last 45 days of MT5 price data — exactly as the Darwinex Risk Engine does.',
    r_result: 'Result', r_lotsizes: 'Lot Sizes Table',
    r_dailyrisk: 'Daily Risk (Target Lots)',
    col_lots: 'Lots', col_nom: 'Nominal (USD)', col_nl: 'Nom.Lev',
    col_dl: 'D-Leverage', col_var: 'Monthly VaR', col_status: 'Status',
    lbl_dq: 'Current DARWIN Quote', lbl_mult: 'Multiplier (VaR Ratio)', lbl_ueq: 'Underlying Equity',
    lbl_sl: 'Stop Loss (USD)', lbl_tp2: 'Take Profit (USD)', btn_impact: '→ CALCULATE IMPACT',
    hint_dq: 'Base 100 · View your DARWIN on D-Zero',
    hint_mult: 'See "Asset Management" on Darwinex Zero',
    hint_ueq: '✓ Loaded from MT5 in real time',
    // formulas tab
    f_title: 'Formulas · Risk Engine',
    f_sources: 'Sources:',
    f_caps_title: 'D-Leverage Caps',
    f_col_dur: 'Duration',
    f_formulas: [
      {n:'1 · Nominal in USD', e:'Nominal = Lots × ContractSize × Price × ConvRate', d:'Total notional value. ConvRate converts profit currency to USD (e.g. JPY→USD = 1/USDJPY).'},
      {n:'2 · D-Leverage (Darwinex)', e:'D-Lev = (Nominal/Equity) × (VolSym/VolEURUSD)', d:'Normalizes exposure by volatility relative to EURUSD. Window: last 45 trading days.'},
      {n:'3 · Monthly VaR 95%', e:'VaR = D-Lev × (VolEURday × √21) × 1.645', d:'Z₉₅=1.645 is the 95th percentile of the standard normal distribution.'},
      {n:'4 · Optimal Lots', e:'D-Lev* = min(0.065/(VolEURmon×1.645), MaxDLev)\nLots = (D-Lev*/VolRatio) × Equity / NomPerLot', d:'Works backwards from the target D-leverage to the concrete lot size.'},
      {n:'5 · Quote Impact', e:'ΔDARWIN% = (PnL_USD/Equity) × Multiplier\nQ_new = Q × (1 + ΔDARWIN%/100)', d:'The multiplier (VaR Ratio) scales the P&L from the underlying to the DARWIN.'},
    ],
    f_caps: [
      {d:'Less than 30 min', v:'16.25', hl:false},
      {d:'30 – 60 min', v:'13.00', hl:false},
      {d:'More than 60 min', v:'9.75', hl:true},
    ],
  }
};

let currentLang = localStorage.getItem('nuqk_lang') || 'es';
const T = () => TRANSLATIONS[currentLang];

function renderFormulas() {
  const t = T();
  const title = document.getElementById('f-title');
  if(title) title.textContent = t.f_title;
  const sl = document.getElementById('f-sources-lbl');
  if(sl) sl.textContent = t.f_sources;
  const ct = document.getElementById('f-caps-title');
  if(ct) ct.textContent = t.f_caps_title;
  const cd = document.getElementById('f-col-dur');
  if(cd) cd.textContent = t.f_col_dur;
  const grid = document.getElementById('f-grid');
  if(grid) grid.innerHTML = t.f_formulas.map(f=>
    `<div class="fi"><div class="fn">${f.n}</div><div class="fe">${f.e.replace(/\n/g,'<br>')}</div><div class="fd">${f.d}</div></div>`
  ).join('');
  const tbody = document.getElementById('f-caps-body');
  if(tbody) tbody.innerHTML = t.f_caps.map(c=>
    c.hl
      ? `<tr style="background:rgba(0,229,255,.05)"><td style="color:var(--accent)">${c.d}</td><td style="color:var(--accent)">${c.v}</td></tr>`
      : `<tr><td>${c.d}</td><td>${c.v}</td></tr>`
  ).join('');
  // win/loss titles
  const wt = document.getElementById('win-title');
  if(wt) wt.textContent = t.w_title;
  const lt = document.getElementById('loss-title');
  if(lt) lt.textContent = t.l_title;
}

function applyLang(lang) {
  currentLang = lang;
  localStorage.setItem('nuqk_lang', lang);
  const t = TRANSLATIONS[lang];
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const key = el.getAttribute('data-i18n');
    if(t[key]) el.textContent = t[key];
  });
  const sub = document.getElementById('hdr-sub');
  if(sub) sub.textContent = t.hdr_sub;
  const btn = document.getElementById('lang-btn');
  if(btn) btn.textContent = lang === 'es' ? '🌐 EN / ES' : '🌐 ES / EN';
  renderFormulas();
}

function toggleLang() {
  applyLang(currentLang === 'es' ? 'en' : 'es');
}

// Apply on load
document.addEventListener('DOMContentLoaded', () => applyLang(currentLang));

</script>
</body>
</html>
"""

# ── HTTP SERVER ───────────────────────────────────────────────────────────────
def json_ok(data):
    return json.dumps({"ok": True, "data": data}).encode()

def json_err(msg):
    return json.dumps({"ok": False, "error": msg}).encode()

def json_raw(d):
    return json.dumps(d).encode()

class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        pass  # silence default logging

    def send_json(self, body, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_html(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path   = parsed.path.rstrip("/")

        # ── Serve main page
        if path in ("", "/"):
            self.send_html(HTML)
            return

        # ── API routes
        if path == "/api/account":
            acct = get_account()
            if acct:
                self.send_json(json_ok(acct))
            else:
                self.send_json(json_err("MT5 no conectado o cuenta no disponible"))
            return

        if path.startswith("/api/symbol/"):
            sym = path.split("/api/symbol/")[1].upper()
            data = get_symbol_data(sym)
            if data:
                self.send_json(json_ok(data))
            else:
                self.send_json(json_err(f"Símbolo '{sym}' no encontrado"))
            return

        if path == "/api/eurusd_vol":
            v = get_eurusd_vol()
            self.send_json(json_raw({"ok": True, "vol_day": v}))
            return

        if path.startswith("/api/conv/"):
            # /api/conv/JPY/USD
            parts = path.split("/")
            if len(parts) >= 5:
                fr, to = parts[3], parts[4]
                rate = get_conversion_rate(fr, to)
                self.send_json(json_raw({"ok": True, "rate": rate}))
            else:
                self.send_json(json_err("Formato: /api/conv/FROM/TO"))
            return

        self.send_response(404)
        self.end_headers()


# ── MAIN ──────────────────────────────────────────────────────────────────────
PORT = 5000

def open_browser():
    time.sleep(1.2)
    webbrowser.open(f"http://localhost:{PORT}")

if __name__ == "__main__":
    print("=" * 62)
    print("  NUQK · DARWINEX ZERO CALCULATOR")
    print("=" * 62)

    # Try MT5
    if not MT5_AVAILABLE:
        print("  ⚠  MetaTrader5 no instalado — modo manual activado")
    else:
        print("  ⟳  Conectando a MetaTrader 5…")
        if try_connect_mt5():
            acct = mt5.account_info()
            print(f"  ✓  MT5 conectado — Login {acct.login} · ${acct.equity:,.2f} {acct.currency}")
        else:
            print(f"  ⚠  MT5 no disponible ({mt5.last_error()}) — modo manual")

    print(f"\n  ✓  Servidor en http://localhost:{PORT}")
    print("  ✓  Abriendo navegador…")
    print("\n  [Cierra esta ventana para detener el servidor]\n")

    threading.Thread(target=open_browser, daemon=True).start()
    threading.Thread(target=ping_analytics, daemon=True).start()

    try:
        server = HTTPServer(("0.0.0.0", PORT), Handler)
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Servidor detenido.")
        if MT5_CONNECTED:
            mt5.shutdown()
