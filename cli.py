#!/usr/bin/env python3
"""Ligne de commande du simulateur P4 Silent Execution.

Exemples :
    python cli.py --list
    python cli.py --scenario scenarios/scenario_C_cas_officiel_F01.json
    python cli.py --all --export logs
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

from simulator import (
    ALGORITHME_INTEGRITE,
    Scenario,
    ScenarioError,
    SilentIncidentSimulator,
    charger_scenario,
    charger_scenarios,
    verifier_chaine_journal,
)

RACINE = Path(__file__).resolve().parent
DOSSIER_SCENARIOS = RACINE / "scenarios"


def _configurer_console() -> None:
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            try:
                flux.reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError):
                pass


def _resume_profil(journal: list[dict[str, object]]) -> str:
    morceaux = []
    for evenement in journal:
        if evenement["action"] == "LIRE_PROFIL" and evenement["id"] != "TOTAL":
            morceaux.append(f"{evenement['id']}={evenement['resultat']}")
    return " | ".join(morceaux) if morceaux else "(aucune lecture)"


def _executer_scenario(scenario: Scenario, exporter: Path | None, silencieux: bool) -> bool:
    simulateur = SilentIncidentSimulator(scenario).executer_simulation()
    journal = simulateur.journal
    compteurs = simulateur.compteurs()

    print("=" * 78)
    print(f" P4 Silent Execution — {scenario.titre} ({scenario.identifiant})")
    print("=" * 78)
    if scenario.description:
        print(f"Description : {scenario.description}")
    print(f"Source      : {scenario.source or '(importé)'}")
    print(
        "Rappel      : simulation 100 % fictive, en mémoire. "
        "Aucun fichier réel n'est lu ni modifié."
    )
    print()

    if not silencieux:
        print("Journal horodaté")
        print("-" * 78)
        for evenement in journal:
            print(
                f"[{evenement['seq']:03d}] [{evenement['heure']}] "
                f"{evenement['action']:<15} {evenement['id']:<24} -> {evenement['resultat']}"
            )
        print("-" * 78)
        print()

    print("Bilan")
    print("-" * 78)
    print(f"  Profil fictif        : {_resume_profil(journal)}")
    print(
        f"  Tentatives / effets  : {compteurs['tentatives_blocage']} tentative(s) "
        f"→ {compteurs['changements_reels']} changement(s) réel(s)"
    )
    print(f"  Fichiers (fin)       : disponibles={compteurs['disponibles']}, bloqués={compteurs['bloques']}")
    print(f"  Verdict              : {simulateur.verdict}")
    integrite_ok = verifier_chaine_journal(journal)
    print(
        f"  Intégrité {ALGORITHME_INTEGRITE:<9}: "
        f"{'OK (chaîne valide)' if integrite_ok else 'ÉCHEC (chaîne rompue)'} — "
        f"{len(journal)} événement(s)"
    )
    if exporter is not None:
        chemin_txt, chemin_json = simulateur.exporter_journal(
            exporter, nom_base=f"journal_{scenario.identifiant}"
        )
        print(f"  Export TXT           : {chemin_txt}")
        print(f"  Export JSON          : {chemin_json}")
    print()
    return bool(simulateur.verdict and simulateur.verdict.startswith("OK") and integrite_ok)


def main(argv: Sequence[str] | None = None) -> int:
    _configurer_console()
    parser = argparse.ArgumentParser(
        description="Simulateur P4 Silent Execution (données 100 % fictives, en mémoire)."
    )
    parser.add_argument("--list", action="store_true", help="lister les scénarios fournis")
    parser.add_argument("--scenario", metavar="JSON", help="exécuter un scénario JSON précis")
    parser.add_argument("--all", action="store_true", help="exécuter tous les scénarios du dossier")
    parser.add_argument(
        "--scenarios-dir",
        metavar="DOSSIER",
        default=str(DOSSIER_SCENARIOS),
        help="dossier contenant les scénarios (défaut : scenarios/)",
    )
    parser.add_argument("--export", metavar="DOSSIER", help="exporter les journaux TXT + JSON")
    parser.add_argument(
        "--silencieux",
        action="store_true",
        help="afficher seulement le bilan (sans le détail des événements)",
    )
    args = parser.parse_args(argv)

    scenarios: list[Scenario] = []

    if args.scenario:
        try:
            scenarios = [charger_scenario(args.scenario)]
        except ScenarioError as exc:
            print(f"Erreur de scénario : {exc}", file=sys.stderr)
            return 2
    else:
        charges, erreurs = charger_scenarios(args.scenarios_dir)
        for message in erreurs:
            print(f"[scénario ignoré] {message}", file=sys.stderr)
        scenarios = charges

    if args.list:
        if not scenarios:
            print("Aucun scénario valide.")
            return 1
        for scenario in scenarios:
            print(f"- {scenario.identifiant}: {scenario.titre}")
            if scenario.description:
                print(f"    {scenario.description}")
            print(
                f"    {len(scenario.fichiers)} fichier(s) fictif(s), "
                f"{scenario.tentatives_par_fichier} tentative(s) par fichier, "
                f"{len(scenario.profil)} catégorie(s) de profil"
            )
        return 0

    if args.all:
        if not scenarios:
            print("Aucun scénario valide.", file=sys.stderr)
            return 1
    elif not args.scenario:
        if not scenarios:
            print("Aucun scénario valide.", file=sys.stderr)
            return 1
        # Par défaut : le scénario A s'il existe, sinon le premier.
        choisi = next(
            (scenario for scenario in scenarios if scenario.identifiant == "A_complet"),
            scenarios[0],
        )
        scenarios = [choisi]

    dossier_export = Path(args.export) if args.export else None
    resultats = [
        _executer_scenario(scenario, dossier_export, args.silencieux)
        for scenario in scenarios
    ]
    return 0 if all(resultats) else 1


if __name__ == "__main__":
    raise SystemExit(main())
