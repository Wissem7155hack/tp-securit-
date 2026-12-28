#!/usr/bin/env python3
"""Genere les journaux d'exemple (TXT + JSON) pour les quatre scenarios fournis.

Usage (depuis le dossier TP) :
    python tools/generer_exemples.py
"""

from __future__ import annotations

import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from simulator import SilentIncidentSimulator, charger_scenarios


def main() -> int:
    dossier_scenarios = RACINE / "scenarios"
    dossier_logs = RACINE / "logs"
    dossier_logs.mkdir(exist_ok=True)

    scenarios, erreurs = charger_scenarios(dossier_scenarios)
    for message in erreurs:
        print(f"[scenario ignoré] {message}", file=sys.stderr)
    if not scenarios:
        print("Aucun scénario valide : impossible de générer les exemples.", file=sys.stderr)
        return 1

    for scenario in scenarios:
        simulateur = SilentIncidentSimulator(scenario).executer_simulation()
        chemin_txt, chemin_json = simulateur.exporter_journal(
            dossier_logs, nom_base=f"exemple_journal_{scenario.identifiant}"
        )
        print(
            f"{scenario.identifiant}: {simulateur.verdict} "
            f"({len(simulateur.journal)} événements) -> {chemin_txt.name}, {chemin_json.name}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
