# -*- coding: utf-8 -*-
"""
Indicateurs Tom DeMark : TD Setup, TD Sequential Countdown, TD Combo Countdown.

Toutes les fonctions travaillent sur de simples listes Python (aucune dépendance
externe). Les bougies sont des dictionnaires : {time, open, high, low, close, volume}.

Règles implémentées (d'après Tom DeMark / Jason Perl, "DeMark Indicators") :

  TD Setup (9 bougies)
    - Buy Setup  : 9 clôtures consécutives < clôture 4 bougies avant.
    - Sell Setup : 9 clôtures consécutives > clôture 4 bougies avant.
    - La 1re bougie du setup correspond automatiquement au "price flip"
      (la bougie précédente ne remplit pas la condition).
    - Perfection Buy  : le bas de la bougie 8 ou 9 <= bas des bougies 6 et 7.
    - Perfection Sell : le haut de la bougie 8 ou 9 >= haut des bougies 6 et 7.
    - TDST : un Buy Setup pose une résistance (plus haut des 9 bougies),
             un Sell Setup pose un support (plus bas des 9 bougies).

  TD Sequential Countdown (13)
    - Démarre à la clôture de la bougie 9 du setup.
    - Buy  : on compte chaque bougie dont la clôture <= bas 2 bougies avant.
    - Sell : on compte chaque bougie dont la clôture >= haut 2 bougies avant.
    - Report de la bougie 13 (Buy) : son bas doit être <= clôture de la bougie 8
      du countdown ; sinon le "13" est différé jusqu'à ce qu'une bougie le valide.

  TD Combo Countdown (13) — version stricte
    - Démarre aussi à la bougie 9 du setup, mais chaque bougie comptée doit, en plus
      de la condition de base, remplir des conditions plus exigeantes :
        Buy  : clôture <= bas 2 bougies avant ET bas < bas précédent
               ET clôture < clôture précédente ET clôture < clôture du dernier compte.
        Sell : symétrique avec les hauts.

  Annulation / recyclage (simplifié)
    - Un setup de sens opposé qui se complète annule le countdown en cours.
    - Un nouveau setup de même sens recycle (redémarre) le countdown.

Remarque : ces règles suivent la méthode publiée par DeMark. Les implémentations
propriétaires (Bloomberg, TradingView…) peuvent différer sur certains cas limites
(recyclage, annulation par franchissement du TDST, etc.).
"""

# Couleurs utilisées pour les marqueurs sur le chart
BUY_SETUP_COLOR = "#26a69a"   # vert  — Buy Setup (sous la bougie)
SELL_SETUP_COLOR = "#ef5350"  # rouge — Sell Setup (au-dessus)
BUY_CD_COLOR = "#42a5f5"      # bleu  — Buy Countdown
SELL_CD_COLOR = "#ffb300"     # orange— Sell Countdown


def _setups(closes):
    """Renvoie (buy, sell) : deux listes d'entiers (0 = rien, 1..9 = numéro de setup)."""
    n = len(closes)
    buy = [0] * n
    sell = [0] * n
    br = sr = 0  # compteurs courants de buy/sell setup
    for i in range(n):
        if i >= 4:
            if closes[i] < closes[i - 4]:
                br, sr = br + 1, 0
            elif closes[i] > closes[i - 4]:
                sr, br = sr + 1, 0
            else:  # clôtures égales : tout retombe à zéro
                br = sr = 0
        # On affiche 1..9 ; au-delà de 9 le setup est terminé (0) jusqu'au prochain flip.
        buy[i] = br if 1 <= br <= 9 else 0
        sell[i] = sr if 1 <= sr <= 9 else 0
    return buy, sell


def _buy_perfected(lows, e):
    """Perfection d'un Buy Setup qui se termine à l'indice e (bougie 9)."""
    return (lows[e - 1] <= lows[e - 3] and lows[e - 1] <= lows[e - 2]) or \
           (lows[e] <= lows[e - 3] and lows[e] <= lows[e - 2])


def _sell_perfected(highs, e):
    """Perfection d'un Sell Setup qui se termine à l'indice e (bougie 9)."""
    return (highs[e - 1] >= highs[e - 3] and highs[e - 1] >= highs[e - 2]) or \
           (highs[e] >= highs[e - 3] and highs[e] >= highs[e - 2])


def _countdown(o, h, l, c, buy_su, sell_su, method):
    """Calcule les countdowns Buy/Sell.

    Retourne (buy_cd, sell_cd, state). state contient notamment :
      - "completed_cd"  : les séquences ayant atteint 13, sous forme de
                          (indice, numéro 1..13, sens) — à tracer EN ENTIER ;
      - "active_*_marks": le countdown ENCORE EN COURS (non terminé), au bord droit.

    Annulation : seul un setup de sens OPPOSÉ annule un countdown actif.
    Un nouveau setup de MÊME sens ne le recycle PAS (sinon le 13 n'aboutit jamais).
    method : "sequential" ou "combo".
    """
    n = len(c)
    buy_cd = [0] * n
    sell_cd = [0] * n
    completed = []        # (indice, numéro, "buy"/"sell") des countdowns atteignant 13

    # État Buy
    b_active = False
    b_count = 0
    b_bar8_close = None   # clôture de la bougie 8 du countdown (report du 13, séquentiel)
    b_last_close = None   # clôture du dernier compte validé (combo)
    b_marks = []          # (indice, numéro) du Buy Countdown en cours
    # État Sell
    s_active = False
    s_count = 0
    s_bar8_close = None
    s_last_close = None
    s_marks = []          # (indice, numéro) du Sell Countdown en cours

    for i in range(n):
        # 1) Setups complétés : démarrage / annulation (pas de recyclage).
        if buy_su[i] == 9:
            s_active, s_count, s_marks = False, 0, []          # annule le sens opposé
            if not b_active:                                   # démarre si rien en cours
                b_active, b_count, b_bar8_close, b_last_close, b_marks = True, 0, None, None, []
        if sell_su[i] == 9:
            b_active, b_count, b_marks = False, 0, []
            if not s_active:
                s_active, s_count, s_bar8_close, s_last_close, s_marks = True, 0, None, None, []

        # 2) Comptage du Buy Countdown
        if b_active and i >= 2:
            cond = c[i] <= l[i - 2]
            if method == "combo":
                cond = (cond and l[i] < l[i - 1] and c[i] < c[i - 1]
                        and (b_last_close is None or c[i] < b_last_close))
            if cond:
                if method == "sequential" and b_count == 12:
                    # Bougie 13 candidate : report tant que bas > clôture de la bougie 8
                    if b_bar8_close is not None and l[i] <= b_bar8_close:
                        b_count = 13
                        buy_cd[i] = 13
                        b_marks.append((i, 13))
                        completed.extend((mi, mc, "buy") for mi, mc in b_marks)
                        b_active, b_marks = False, []
                    # sinon : différé, on n'avance pas (b_count reste 12)
                else:
                    b_count += 1
                    if b_count == 8:
                        b_bar8_close = c[i]
                    b_last_close = c[i]
                    buy_cd[i] = b_count
                    b_marks.append((i, b_count))
                    if b_count == 13:
                        completed.extend((mi, mc, "buy") for mi, mc in b_marks)
                        b_active, b_marks = False, []

        # 3) Comptage du Sell Countdown
        if s_active and i >= 2:
            cond = c[i] >= h[i - 2]
            if method == "combo":
                cond = (cond and h[i] > h[i - 1] and c[i] > c[i - 1]
                        and (s_last_close is None or c[i] > s_last_close))
            if cond:
                if method == "sequential" and s_count == 12:
                    if s_bar8_close is not None and h[i] >= s_bar8_close:
                        s_count = 13
                        sell_cd[i] = 13
                        s_marks.append((i, 13))
                        completed.extend((mi, mc, "sell") for mi, mc in s_marks)
                        s_active, s_marks = False, []
                else:
                    s_count += 1
                    if s_count == 8:
                        s_bar8_close = c[i]
                    s_last_close = c[i]
                    sell_cd[i] = s_count
                    s_marks.append((i, s_count))
                    if s_count == 13:
                        completed.extend((mi, mc, "sell") for mi, mc in s_marks)
                        s_active, s_marks = False, []

    state = {
        "buy_active": b_active, "buy_count": b_count,
        "sell_active": s_active, "sell_count": s_count,
        # séquences complétées (1..13) à tracer en entier dans l'historique
        "completed_cd": completed,
        # bougies du countdown ENCORE EN COURS (liste vide s'il est terminé/inactif)
        "active_buy_marks": b_marks if b_active else [],
        "active_sell_marks": s_marks if s_active else [],
    }
    return buy_cd, sell_cd, state


def _interpret(events, method):
    """Petite phrase d'interprétation basée sur l'événement le plus récent."""
    if not events:
        return "Aucun signal TD complété sur la période analysée."
    last = events[0]  # events est trié du plus récent au plus ancien
    m = "Sequential" if method == "sequential" else "Combo"
    if "Countdown" in last["label"]:
        if last["side"] == "buy":
            return (f"Dernier signal : TD {m} Buy Countdown 13 le {last['time']}. "
                    "Épuisement baissier possible — surveiller un retournement à la hausse.")
        return (f"Dernier signal : TD {m} Sell Countdown 13 le {last['time']}. "
                "Épuisement haussier possible — surveiller un retournement à la baisse.")
    if last["side"] == "buy":
        return (f"Dernier signal : TD Buy Setup 9 le {last['time']}. "
                "Pression vendeuse mûre ; un Countdown peut suivre.")
    return (f"Dernier signal : TD Sell Setup 9 le {last['time']}. "
            "Pression acheteuse mûre ; un Countdown peut suivre.")


def build_analysis(candles, method):
    """Construit toutes les données prêtes pour le frontend.

    Renvoie : markers, priceLines (TDST), events (récents), status.
    """
    n = len(candles)
    times = [x["time"] for x in candles]
    o = [x["open"] for x in candles]
    h = [x["high"] for x in candles]
    l = [x["low"] for x in candles]
    c = [x["close"] for x in candles]

    buy_su, sell_su = _setups(c)
    buy_cd, sell_cd, state = _countdown(o, h, l, c, buy_su, sell_su, method)

    # --- Marqueurs (chiffres TD sur les bougies) ---
    # Règle d'affichage :
    #   • Historique -> séquences ENTIÈRES, uniquement si COMPLÉTÉES :
    #       Setup complété     -> 1..9   |   Countdown complété -> 1..13
    #     (les amorces avortées qui n'aboutissent pas ne sont PAS tracées)
    #   • Période en cours -> le setup et/ou le countdown du moment, même non terminés.
    markers = []

    def _setup_mk(idx, num, side):
        done = (num == 9)
        if side == "buy":
            return {"time": times[idx], "position": "belowBar", "color": BUY_SETUP_COLOR,
                    "shape": "arrowUp" if done else "circle", "text": str(num)}
        return {"time": times[idx], "position": "aboveBar", "color": SELL_SETUP_COLOR,
                "shape": "arrowDown" if done else "circle", "text": str(num)}

    def _cd_mk(idx, num, side):
        done = (num == 13)
        if side == "buy":
            return {"time": times[idx], "position": "belowBar", "color": BUY_CD_COLOR,
                    "shape": "arrowUp" if done else "circle", "text": str(num)}
        return {"time": times[idx], "position": "aboveBar", "color": SELL_CD_COLOR,
                "shape": "arrowDown" if done else "circle", "text": str(num)}

    # 1) Setups complétés (9) -> on trace la séquence entière 1..9.
    for i in range(n):
        if buy_su[i] == 9:
            for j in range(i - 8, i + 1):
                markers.append(_setup_mk(j, buy_su[j], "buy"))
        if sell_su[i] == 9:
            for j in range(i - 8, i + 1):
                markers.append(_setup_mk(j, sell_su[j], "sell"))

    # 2) Countdowns complétés (13) -> séquence entière 1..13.
    for idx, num, side in state["completed_cd"]:
        markers.append(_cd_mk(idx, num, side))

    # 3) Setup EN COURS (incomplet) au bord droit : numéros 1..k.
    kb = buy_su[n - 1]
    if 1 <= kb <= 8:
        for idx in range(n - kb, n):
            markers.append(_setup_mk(idx, buy_su[idx], "buy"))
    ks = sell_su[n - 1]
    if 1 <= ks <= 8:
        for idx in range(n - ks, n):
            markers.append(_setup_mk(idx, sell_su[idx], "sell"))

    # 4) Countdown EN COURS (incomplet) : numéros déjà comptés.
    for idx, num in state["active_buy_marks"]:
        markers.append(_cd_mk(idx, num, "buy"))
    for idx, num in state["active_sell_marks"]:
        markers.append(_cd_mk(idx, num, "sell"))

    markers.sort(key=lambda m: m["time"])  # tri stable (croissant par date)

    # --- Événements (setups 9 et countdowns 13) ---
    events = []
    for i in range(n):
        if buy_su[i] == 9:
            res = max(h[i - 8:i + 1])
            events.append({"time": times[i], "side": "buy", "label": "TD Buy Setup 9",
                           "detail": ("parfait" if _buy_perfected(l, i) else "imparfait")
                                     + f" · TDST rés. {res:.2f}"})
        if sell_su[i] == 9:
            sup = min(l[i - 8:i + 1])
            events.append({"time": times[i], "side": "sell", "label": "TD Sell Setup 9",
                           "detail": ("parfait" if _sell_perfected(h, i) else "imparfait")
                                     + f" · TDST sup. {sup:.2f}"})
    m_name = "Sequential" if method == "sequential" else "Combo"
    for i in range(n):
        if buy_cd[i] == 13:
            events.append({"time": times[i], "side": "buy",
                           "label": f"TD {m_name} Buy Countdown 13",
                           "detail": "signal d'épuisement baissier"})
        if sell_cd[i] == 13:
            events.append({"time": times[i], "side": "sell",
                           "label": f"TD {m_name} Sell Countdown 13",
                           "detail": "signal d'épuisement haussier"})
    events.sort(key=lambda e: e["time"])
    events = events[-15:][::-1]  # 15 plus récents, du plus récent au plus ancien

    # --- Niveaux TDST les plus récents ---
    price_lines = []
    last_buy9 = max([i for i in range(n) if buy_su[i] == 9], default=None)
    last_sell9 = max([i for i in range(n) if sell_su[i] == 9], default=None)
    if last_buy9 is not None:
        price_lines.append({"price": round(max(h[last_buy9 - 8:last_buy9 + 1]), 4),
                            "color": SELL_SETUP_COLOR, "title": "TDST resistance"})
    if last_sell9 is not None:
        price_lines.append({"price": round(min(l[last_sell9 - 8:last_sell9 + 1]), 4),
                            "color": BUY_SETUP_COLOR, "title": "TDST support"})

    # --- Statut courant (dernière bougie) ---
    if buy_su[n - 1]:
        cur_setup = f"TD Buy Setup en cours : {buy_su[n - 1]}/9"
    elif sell_su[n - 1]:
        cur_setup = f"TD Sell Setup en cours : {sell_su[n - 1]}/9"
    else:
        cur_setup = "Aucun setup actif sur la derniere bougie."

    if state["buy_active"]:
        cur_cd = f"TD {m_name} Buy Countdown en cours : {state['buy_count']}/13"
    elif state["sell_active"]:
        cur_cd = f"TD {m_name} Sell Countdown en cours : {state['sell_count']}/13"
    else:
        cur_cd = "Aucun countdown actif."

    return {
        "markers": markers,
        "priceLines": price_lines,
        "events": events,
        "status": {
            "setup": cur_setup,
            "countdown": cur_cd,
            "interpretation": _interpret(events, method),
        },
    }
