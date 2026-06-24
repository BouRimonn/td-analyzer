# TD Analyzer — Tom DeMark (TD Sequential & TD Combo)

Application web locale pour analyser n'importe quel ticker avec les indicateurs
**Tom DeMark** : **TD Setup**, **TD Sequential Countdown** et **TD Combo Countdown**,
sur plusieurs périodes, avec un vrai chart en bougies (zoom / pan / crosshair).

Il suffit de taper un ticker — l'analyse est calculée et affichée automatiquement.

## Lancer l'application

1. Double-clique sur **`run.bat`** (ou, dans un terminal : `python server.py`).
2. Le navigateur s'ouvre sur `http://127.0.0.1:8765`.
3. Tape un ticker (ex. `AAPL`, `MSFT`, `BTC-USD`, `TSLA`, `EURUSD=X`, `^GSPC`) → **Analyser**.

Aucune installation : seul **Python 3** (déjà présent) est requis — l'app n'utilise
que la bibliothèque standard. Données de marché via l'API publique de Yahoo Finance
(connexion internet nécessaire).

## Utilisation

- **Méthode** : bascule entre `TD Sequential` et `TD Combo` (le Setup est identique,
  seul le Countdown change).
- **Période** : boutons prêts à l'emploi, dont les deux demandés —
  **`D · 2 ans`** (daily / 2 ans) et **`W · 5 ans`** (weekly / 5 ans) —
  plus `D · 1 an`, `D · 6 mois`, `W · 10 ans`, `M · Max`.
- **Chart** : molette = zoom, clic-glisser = déplacement, crosshair au survol.

### Lecture du chart

| Élément | Signification |
|---|---|
| ▲ **9** vert / ▼ **9** rouge | **Setup** complété (Buy / Sell) |
| ▲ **13** bleu / ▼ **13** orange | **Countdown** complété (Buy / Sell) |
| Petits numéros au **bord droit** | Setup / Countdown **en cours** (non terminé) |
| Lignes pointillées **TDST** | support / résistance issus du dernier setup |

> **Affichage volontairement épuré** : sur l'historique, seuls les signaux **réellement
> complétés** (9 et 13) sont marqués, pour garder le graphique lisible. Le **comptage en
> direct** (ex. `4/9`, `7/13`) n'apparaît que pour la période **en cours**, à droite.

Le panneau de droite résume le **statut courant** (setup/countdown en cours),
les **signaux récents** (avec perfection et niveaux TDST) et une **interprétation**.

## Méthodologie implémentée

**TD Setup (9 bougies)**
- *Buy* : 9 clôtures consécutives `<` clôture 4 bougies avant.
- *Sell* : 9 clôtures consécutives `>` clôture 4 bougies avant.
- *Perfection Buy* : bas de la bougie 8 ou 9 `≤` bas des bougies 6 et 7 (symétrique en Sell).
- *TDST* : un Buy Setup pose une résistance (plus haut des 9 bougies) ;
  un Sell Setup pose un support (plus bas des 9 bougies).

**TD Sequential Countdown (13)** — démarre à la bougie 9 du setup
- *Buy* : compte chaque bougie dont la clôture `≤` bas 2 bougies avant.
- *Sell* : clôture `≥` haut 2 bougies avant.
- *Report du 13* : pour le Buy, le bas de la bougie 13 doit être `≤` clôture de la
  bougie 8 du countdown (sinon le 13 est différé).

**TD Combo Countdown (13)** — version stricte
- En plus de la condition de base, chaque bougie comptée doit faire un bas plus bas
  que la précédente, une clôture plus basse que la précédente, et une clôture
  inférieure à celle du dernier compte (symétrique en Sell).

**Annulation / recyclage (simplifié)** : un setup de sens opposé annule le countdown ;
un nouveau setup de même sens le redémarre.

> ⚠️ Ces règles suivent la méthode publiée par DeMark (Tom DeMark / Jason Perl,
> *DeMark Indicators*). Les implémentations propriétaires (Bloomberg, TradingView…)
> peuvent différer sur certains cas limites (recyclage, annulations avancées).
> Outil éducatif — ne constitue pas un conseil en investissement.

## Fichiers

```
server.py   serveur local + récupération des données Yahoo Finance
td.py       calcul des indicateurs TD (Setup, Sequential, Combo)
web/        interface (chart en bougies + panneau d'analyse)
run.bat     lanceur (double-clic)
```

## Dépannage

- **« Ticker introuvable »** : vérifie le symbole sur finance.yahoo.com
  (cryptos en `BTC-USD`, forex en `EURUSD=X`, indices en `^GSPC`, Paris en `AIR.PA`…).
- **« Connexion impossible »** : vérifie ta connexion internet / un éventuel proxy.
- **Le port 8765 est occupé** : lance avec un autre port —
  `set PORT=9000 && python server.py`.
