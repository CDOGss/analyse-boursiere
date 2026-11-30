"""Benchmarks : « acheter l'indice chaque soir » comme témoins.

Pour chaque jour évalué, on mesure le rendement d'un indice si on l'avait
acheté à la clôture du jour d'achat et revendu :
  - à l'ouverture du lendemain (overnight, comparable au scénario « ouverture »),
  - à la clôture du lendemain (séance complète, comparable au scénario « 17h »).

Indice principal : CAC 40 (config.INDICE_BENCHMARK). C'est lui qui sert à
mesurer l'ALPHA (talent) de la stratégie vs la simple exposition au marché.
Benchmarks européens complémentaires (config.BENCHMARKS_EUROPE : STOXX Europe
600, MSCI Europe) : affichés sur les courbes, rangés sous la clé « autres ».

Calculé une fois par jour évalué et mis en cache dans data/benchmark.json
(données journalières uniquement, robuste) :
    {date_eval: {date_achat, overnight_pct, session_pct,          # CAC 40
                 autres: {code: {overnight_pct, session_pct}}}}    # Europe
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import yfinance as yf

import config
from app.market import nombre_valide


def _charger() -> dict:
    if config.FICHIER_BENCHMARK.exists():
        with open(config.FICHIER_BENCHMARK, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _sauver(d: dict) -> None:
    with open(config.FICHIER_BENCHMARK, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2, allow_nan=False)


def _telecharger(ticker: str, debut: dt.date, fin: dt.date) -> pd.DataFrame | None:
    """Cours journaliers [debut, fin] d'un ticker, lignes incomplètes écartées."""
    try:
        df = yf.download(ticker, start=debut.strftime("%Y-%m-%d"),
                         end=(fin + dt.timedelta(days=1)).strftime("%Y-%m-%d"),
                         interval="1d", auto_adjust=False, progress=False)
    except Exception:
        return None
    if df is None or df.empty:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    # Séance non encore publiée → Open/Close NaN : on l'écarte plutôt que de
    # propager un NaN (cf. market.nombre_valide).
    return df.dropna(subset=["Open", "Close"])


def _rendements(df: pd.DataFrame | None, date_achat: dt.date,
                date_eval: dt.date) -> dict | None:
    """Overnight et séance complète entre la clôture d'achat et le jour évalué."""
    if df is None or df.empty:
        return None
    avant = df[df.index.date <= date_achat]
    jour = df[df.index.date == date_eval]
    if avant.empty or jour.empty:
        return None
    cloture_achat = nombre_valide(avant["Close"].iloc[-1])
    ouverture_eval = nombre_valide(jour["Open"].iloc[0])
    cloture_eval = nombre_valide(jour["Close"].iloc[0])
    if not cloture_achat or ouverture_eval is None or cloture_eval is None:
        return None
    return {
        "overnight_pct": round((ouverture_eval / cloture_achat - 1) * 100, 3),
        "session_pct": round((cloture_eval / cloture_achat - 1) * 100, 3),
    }


def assurer(date_eval: dt.date, date_achat: dt.date) -> None:
    """Calcule et met en cache les références d'un jour évalué (si absentes).

    Complète aussi les benchmarks européens manquants d'une date déjà en cache
    (ajout d'un nouvel indice → il se remplit tout seul au fil des runs).
    """
    cache = _charger()
    cle = date_eval.isoformat()
    debut = date_achat - dt.timedelta(days=6)
    modifie = False

    entree = cache.get(cle)
    if entree is None:
        ref = _rendements(_telecharger(config.INDICE_BENCHMARK, debut, date_eval),
                          date_achat, date_eval)
        if ref is None:
            return
        entree = {"date_achat": date_achat.isoformat(), **ref}
        cache[cle] = entree
        modifie = True

    autres = entree.setdefault("autres", {})
    for code, b in config.BENCHMARKS_EUROPE.items():
        if code in autres:
            continue
        r = _rendements(_telecharger(b["ticker"], debut, date_eval), date_achat, date_eval)
        if r is not None:
            autres[code] = r
            modifie = True

    if modifie:
        _sauver(cache)


def completer_historique() -> dict[str, int]:
    """Rattrape les benchmarks européens sur TOUTES les dates déjà en cache.

    Un seul téléchargement par ticker couvrant toute la période (au lieu d'un
    appel par date). Idempotent : ne remplit que les trous.
    Retourne {code: nombre de dates complétées}.
    """
    cache = _charger()
    if not cache:
        return {}
    dates_achat = [dt.date.fromisoformat(e["date_achat"]) for e in cache.values()]
    dates_eval = [dt.date.fromisoformat(d) for d in cache]
    debut = min(dates_achat) - dt.timedelta(days=6)
    fin = max(dates_eval)

    bilan_ajouts: dict[str, int] = {}
    for code, b in config.BENCHMARKS_EUROPE.items():
        manquantes = [d for d, e in cache.items() if code not in e.get("autres", {})]
        if not manquantes:
            bilan_ajouts[code] = 0
            continue
        df = _telecharger(b["ticker"], debut, fin)
        n = 0
        for d in manquantes:
            e = cache[d]
            r = _rendements(df, dt.date.fromisoformat(e["date_achat"]),
                            dt.date.fromisoformat(d))
            if r is not None:
                e.setdefault("autres", {})[code] = r
                n += 1
        bilan_ajouts[code] = n

    if any(bilan_ajouts.values()):
        _sauver(cache)
    return bilan_ajouts


def references() -> dict:
    """Retourne {date_eval: {overnight_pct, session_pct, date_achat, autres}}."""
    return _charger()
