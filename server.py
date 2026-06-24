# -*- coding: utf-8 -*-
"""
Serveur local pour l'analyse Tom DeMark (TD Sequential & TD Combo).

Uniquement la bibliothèque standard de Python — aucune installation requise.
Récupère les bougies depuis l'API publique de Yahoo Finance puis renvoie
l'analyse TD calculée dans td.py.

Lancement :  python server.py
Puis ouvrir : http://127.0.0.1:8765  (le navigateur s'ouvre tout seul)
"""

import datetime
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from td import build_analysis

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
PORT = int(os.environ.get("PORT", "8765"))
# 127.0.0.1 en local ; 0.0.0.0 sur un hébergeur (défini via la variable HOST).
HOST = os.environ.get("HOST", "127.0.0.1")

# Périodes / intervalles autorisés (validation des paramètres)
VALID_RANGES = {"1mo", "3mo", "6mo", "1y", "2y", "5y", "10y", "ytd", "max"}
VALID_INTERVALS = {"1d", "1wk", "1mo"}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# Hôtes Yahoo (bascule en cas de blocage) + cache mémoire + cookies partagés.
YAHOO_HOSTS = ("query1.finance.yahoo.com", "query2.finance.yahoo.com")
_CACHE = {}          # (symbol, range, interval) -> (timestamp, (candles, meta))
_CACHE_TTL = 900     # 15 minutes
_cookies = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_cookies))


def _yahoo_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with _opener.open(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _warm_cookies():
    """Récupère des cookies Yahoo (aide à passer certains blocages 401/403/429)."""
    try:
        req = urllib.request.Request("https://fc.yahoo.com", headers={"User-Agent": UA})
        _opener.open(req, timeout=10).read()
    except Exception:
        pass


def _parse_result(res):
    """Transforme la réponse Yahoo en liste de bougies + métadonnées."""
    meta = res.get("meta", {}) or {}
    ts = res.get("timestamp") or []
    quote = ((res.get("indicators", {}) or {}).get("quote") or [{}])[0]
    opens = quote.get("open") or []
    highs = quote.get("high") or []
    lows = quote.get("low") or []
    closes = quote.get("close") or []
    vols = quote.get("volume") or []

    by_date = {}  # déduplication par date (Yahoo répète parfois la dernière bougie)
    for i, t in enumerate(ts):
        o, h, l, c = opens[i], highs[i], lows[i], closes[i]
        if o is None or h is None or l is None or c is None:
            continue
        day = datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%d")
        v = vols[i] if i < len(vols) and vols[i] is not None else 0
        by_date[day] = {"time": day, "open": o, "high": h, "low": l,
                        "close": c, "volume": v}
    candles = [by_date[d] for d in sorted(by_date)]  # tri chronologique, dates uniques
    return candles, meta


def fetch_yahoo(symbol, rng, itv):
    """Récupère les bougies (cache 15 min + bascule d'hôte + nouvelle tentative)."""
    key = (symbol, rng, itv)
    now = time.time()
    cached = _CACHE.get(key)
    if cached and now - cached[0] < _CACHE_TTL:
        return cached[1]

    last_code = None
    for attempt in range(3):
        host = YAHOO_HOSTS[attempt % len(YAHOO_HOSTS)]
        url = (f"https://{host}/v8/finance/chart/{urllib.parse.quote(symbol)}"
               f"?range={rng}&interval={itv}&includePrePost=false")
        try:
            data = _yahoo_json(url)
        except urllib.error.HTTPError as e:
            last_code = e.code
            if e.code == 404:
                raise ValueError("Ticker introuvable sur Yahoo Finance.")
            if e.code in (401, 403, 429):
                _warm_cookies()
            continue
        except urllib.error.URLError:
            continue

        chart = data.get("chart", {})
        if chart.get("error"):
            raise ValueError(chart["error"].get("description") or "Symbole introuvable.")
        result = chart.get("result")
        if not result:
            raise ValueError("Aucune donnée renvoyée pour ce symbole.")
        candles, meta = _parse_result(result[0])
        _CACHE[key] = (now, (candles, meta))
        return candles, meta

    if last_code:
        raise ValueError(f"Yahoo Finance momentanément indisponible (HTTP {last_code}). Réessaie dans un instant.")
    raise ValueError("Impossible de joindre Yahoo Finance. Vérifie la connexion et réessaie.")


class Handler(BaseHTTPRequestHandler):
    # --- helpers d'envoi ---
    def _send_bytes(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, code, obj):
        self._send_bytes(code, json.dumps(obj).encode("utf-8"),
                         "application/json; charset=utf-8")

    def _serve_file(self, name, ctype):
        path = os.path.join(WEB, name)
        if not os.path.isfile(path):
            return self._send_json(404, {"error": f"Fichier introuvable : {name}"})
        with open(path, "rb") as f:
            self._send_bytes(200, f.read(), ctype)

    # --- routage ---
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            return self._serve_file("index.html", "text/html; charset=utf-8")
        if path == "/lib.js":
            return self._serve_file("lightweight-charts.standalone.production.js",
                                    "application/javascript; charset=utf-8")
        if path == "/api/analyze":
            return self._api(urllib.parse.parse_qs(parsed.query))
        self._send_json(404, {"error": "Not found"})

    def _api(self, qs):
        try:
            ticker = (qs.get("ticker", [""])[0] or "").strip().upper()
            rng = qs.get("range", ["2y"])[0]
            itv = qs.get("interval", ["1d"])[0]
            method = qs.get("method", ["sequential"])[0]
            method = method if method in ("sequential", "combo") else "sequential"

            if not ticker:
                return self._send_json(400, {"error": "Ticker manquant."})
            if rng not in VALID_RANGES or itv not in VALID_INTERVALS:
                return self._send_json(400, {"error": "Période ou intervalle invalide."})

            candles, meta = fetch_yahoo(ticker, rng, itv)
            if len(candles) < 10:
                return self._send_json(400, {
                    "error": "Pas assez de données pour ce symbole/période."})

            analysis = build_analysis(candles, method)
            payload = {
                "ticker": ticker,
                "range": rng,
                "interval": itv,
                "method": method,
                "meta": {
                    "symbol": meta.get("symbol", ticker),
                    "currency": meta.get("currency", ""),
                    "exchange": meta.get("fullExchangeName") or meta.get("exchangeName", ""),
                    "type": meta.get("instrumentType", ""),
                    "price": meta.get("regularMarketPrice"),
                },
                "candles": candles,
            }
            payload.update(analysis)
            self._send_json(200, payload)

        except urllib.error.HTTPError as e:
            msg = ("Ticker introuvable sur Yahoo Finance." if e.code == 404
                   else f"Yahoo Finance a renvoyé une erreur HTTP {e.code}.")
            self._send_json(502, {"error": msg})
        except urllib.error.URLError as e:
            self._send_json(502, {"error": f"Connexion impossible à Yahoo Finance : {e.reason}"})
        except ValueError as e:
            self._send_json(400, {"error": str(e)})
        except Exception as e:  # filet de sécurité
            self._send_json(500, {"error": f"Erreur interne : {e}"})

    def log_message(self, fmt, *args):
        # Journal concis : on ignore le bruit des fichiers statiques.
        if "/api/" in (self.path or ""):
            sys.stderr.write("  %s\n" % (fmt % args))


def main():
    local = HOST in ("127.0.0.1", "localhost")
    url = f"http://127.0.0.1:{PORT}"
    try:
        httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as e:
        print("=" * 56)
        print(f"[ERREUR] Demarrage impossible sur le port {PORT}.")
        print(f"  -> {e}")
        print("Le port est probablement deja utilise (une autre fenetre TD Analyzer ?).")
        print("Ferme l'autre fenetre, ou lance avec un autre port :")
        print("    set PORT=9000 && python server.py")
        print("=" * 56)
        if local:
            input("Appuie sur Entree pour fermer...")
        return
    print("=" * 56)
    print("  Analyse Tom DeMark — TD Sequential & TD Combo")
    if local:
        print(f"  Ouvre dans le navigateur : {url}")
        print("  (Garde cette fenetre ouverte. Ctrl+C pour arreter.)")
    else:
        print(f"  En ligne — ecoute sur {HOST}:{PORT}")
    print("=" * 56)
    if local and not os.environ.get("TD_NO_BROWSER") and "--no-browser" not in sys.argv:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
        httpd.server_close()


if __name__ == "__main__":
    main()
