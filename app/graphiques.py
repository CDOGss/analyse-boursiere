"""Graphiques de plus/moins-values (PNG), affichables directement sur GitHub.

Génère 3 visuels mis à jour à chaque exécution :
  1. P&L cumulé (stratégie nette de frais) vs CAC 40 — bat-on le marché ?
  2. Plus/moins-values journalières au 17h (barres vert/rouge).
  3. Comparaison cumulée des 4 moments de revente (ouverture/9h30/midi/17h).

Backend « Agg » : fonctionne sans écran (CI / serveur).
"""
from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

import config  # noqa: E402
from app import benchmark, bilan  # noqa: E402

VERT, ROUGE, BLEU, GRIS = "#1a9850", "#d73027", "#2c7fb8", "#888888"


def _cumul(valeurs: list[float]) -> list[float]:
    total, sortie = 0.0, []
    for v in valeurs:
        total += v
        sortie.append(total)
    return sortie


# Benchmarks européens tracés en plus du CAC (même ordre/couleurs que la page)
COULEURS_EUROPE = {"stoxx600": "#7b6fd6", "msci_europe": "#e07a2e"}
TIRETS_EUROPE = {"stoxx600": (0, (1.5, 3)), "msci_europe": (0, (7, 3, 1.5, 3))}


def _series():
    """Construit les séries journalières (dates, P&L par scénario, frais, et
    P&L en € du même capital placé sur chaque benchmark)."""
    jours = bilan._jours()
    refs = benchmark.references()
    dates, pnl, frais, cac_ref = [], {s: [] for s in bilan.SCENARIOS}, [], []
    europe = {code: [] for code in config.BENCHMARKS_EUROPE}
    cle = config.BENCH_CLE_REFERENCE
    for date, b in jours.items():
        dates.append(date)
        for s in bilan.SCENARIOS:
            pnl[s].append(b["sommes"][s] or 0.0)
        frais.append(bilan._cout_jour(b["n"]))
        ref = refs.get(date)
        capital = b["n"] * config.ALLOCATION_PAR_ACTION
        # Benchmark comparable à la sortie de référence (overnight si l'on
        # revend à l'ouverture, séance complète si l'on garde jusqu'à 17h).
        cac_ref.append(capital * ref[cle] / 100 if ref else 0.0)
        autres = (ref or {}).get("autres", {})
        for code in europe:
            r = autres.get(code)
            europe[code].append(capital * r[cle] / 100 if r else 0.0)
    return dates, pnl, frais, cac_ref, europe


def _style_dates(ax, dates):
    # ~14 étiquettes max (la dernière toujours visible) : au-delà, elles se
    # chevauchent et l'axe devient illisible.
    pas = max(1, -(-len(dates) // 14))
    idx = sorted(set(range(0, len(dates), pas)) | {len(dates) - 1})
    ax.set_xticks(idx)
    ax.set_xticklabels([dates[i][5:] for i in idx], rotation=45, ha="right", fontsize=8)
    ax.axhline(0, color=GRIS, linewidth=0.8)
    ax.grid(True, axis="y", alpha=0.3)


def generer() -> list[str]:
    dates, pnl, frais, cac_ref, europe = _series()
    chemins: list[str] = []
    if not dates:
        return chemins

    # 1) P&L cumulé net vs CAC 40 (sortie de référence)
    net_ref = [p - f for p, f in zip(pnl[bilan.REF], frais)]
    cum_strat = _cumul(net_ref)
    cum_cac = _cumul(cac_ref)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.plot(range(len(dates)), cum_strat, marker="o", markersize=3, color=BLEU,
            linewidth=2, label=f"Stratégie ({bilan.LIB_REF.lower()}, net de frais)")
    ax.plot(range(len(dates)), cum_cac, color=GRIS,
            linewidth=1.6, linestyle="--", label="CAC 40 (acheté chaque soir)")
    for code, serie in europe.items():
        ax.plot(range(len(dates)), _cumul(serie), color=COULEURS_EUROPE.get(code, GRIS),
                linewidth=1.5, linestyle=TIRETS_EUROPE.get(code, ":"),
                label=f"{config.BENCHMARKS_EUROPE[code]['nom']} (même capital)")
    ax.fill_between(range(len(dates)), cum_strat, cum_cac,
                    where=[a >= b for a, b in zip(cum_strat, cum_cac)],
                    color=VERT, alpha=0.15)
    ax.fill_between(range(len(dates)), cum_strat, cum_cac,
                    where=[a < b for a, b in zip(cum_strat, cum_cac)],
                    color=ROUGE, alpha=0.15)
    ax.set_title("P&L cumulé : stratégie vs CAC 40 et indices européens")
    ax.set_ylabel("€ cumulés")
    ax.legend(fontsize=8)
    _style_dates(ax, dates)
    fig.tight_layout()
    c1 = config.DOSSIER_RAPPORTS / "graph_cumul.png"
    fig.savefig(c1, dpi=110); plt.close(fig); chemins.append(str(c1))

    # 2) Plus/moins-values journalières à la sortie de référence
    fig, ax = plt.subplots(figsize=(9, 4))
    couleurs = [VERT if v >= 0 else ROUGE for v in pnl[bilan.REF]]
    ax.bar(range(len(dates)), pnl[bilan.REF], color=couleurs)
    ax.set_title(f"Plus / moins-values par jour "
                 f"(revente à l'{bilan.LIB_REF.lower()})")
    ax.set_ylabel("€")
    ax.yaxis.set_major_locator(MaxNLocator(nbins=8))
    _style_dates(ax, dates)
    fig.tight_layout()
    c2 = config.DOSSIER_RAPPORTS / "graph_journalier.png"
    fig.savefig(c2, dpi=110); plt.close(fig); chemins.append(str(c2))

    # 3) Comparaison cumulée des 4 sorties
    fig, ax = plt.subplots(figsize=(9, 4.5))
    couleurs_sc = {"ouverture": "#fdae61", "premiere_demi_heure": "#abd9e9",
                   "mi_journee": "#2c7fb8", "h17": "#1a9850"}
    for s in bilan.SCENARIOS:
        ax.plot(range(len(dates)), _cumul(pnl[s]), marker=".",
                label=bilan.LIBELLES[s], color=couleurs_sc[s])
    ax.set_title("Quel moment de revente ? (P&L cumulé, brut)")
    ax.set_ylabel("€ cumulés")
    ax.legend(fontsize=8)
    _style_dates(ax, dates)
    fig.tight_layout()
    c3 = config.DOSSIER_RAPPORTS / "graph_sorties.png"
    fig.savefig(c3, dpi=110); plt.close(fig); chemins.append(str(c3))

    _ecrire_md()
    return chemins


def _ecrire_md() -> None:
    lib = bilan.LIB_REF.lower()
    contenu = f"""# Graphiques — plus / moins-values

_Mis à jour à chaque exécution. Apparaissent dès les premières positions évaluées.
Sortie de référence : **{lib}**._

## P&L cumulé : stratégie (net de frais) vs CAC 40, STOXX Europe 600, MSCI Europe
![P&L cumulé](graph_cumul.png)

Zone verte = la stratégie bat le CAC 40 ; zone rouge = elle fait moins bien.
Les indices européens sont mesurés via des ETF capitalisants cotés sur Euronext
(MEUD.PA pour le STOXX 600, IMAE.AS pour le MSCI Europe), même capital acheté
chaque soir.

## Plus / moins-values par jour (revente à l'{lib})
![Journalier](graph_journalier.png)

## Quel moment de revente est le meilleur ?
![Sorties](graph_sorties.png)
"""
    (config.DOSSIER_RAPPORTS / "graphiques.md").write_text(contenu, encoding="utf-8")
