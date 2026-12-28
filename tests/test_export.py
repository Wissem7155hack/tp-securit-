"""Tests de l'export du journal (TXT + JSON) et de son integrite."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from simulator import (
    SilentIncidentSimulator,
    charger_scenario,
    parse_scenario,
    verifier_chaine_journal,
)

DOSSIER_SCENARIOS = RACINE / "scenarios"


class HorlogeFixe:
    def __init__(self) -> None:
        self.courant = datetime(2026, 1, 15, 10, 0, 0)

    def __call__(self) -> datetime:
        self.courant += timedelta(milliseconds=100)
        return self.courant


class TestExportJournal(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario = charger_scenario(
            DOSSIER_SCENARIOS / "scenario_C_cas_officiel_F01.json"
        )
        self.sim = SilentIncidentSimulator(self.scenario, horloge=HorlogeFixe())
        self.sim.executer_simulation()

    def test_export_complet_txt_et_json(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            chemin_txt, chemin_json = self.sim.exporter_journal(
                dossier, nom_base="journal_test"
            )
            self.assertTrue(chemin_txt.exists())
            self.assertTrue(chemin_json.exists())
            self.assertEqual(chemin_txt.parent, Path(dossier))
            self.assertEqual(chemin_txt.name, "journal_test.txt")
            self.assertEqual(chemin_json.name, "journal_test.json")

            texte = chemin_txt.read_text(encoding="utf-8")
            self.assertIn("P4 Silent Execution — Journal d'audit", texte)
            self.assertIn(self.scenario.titre, texte)
            self.assertIn("Aucun fichier réel n'a été touché", texte)
            self.assertIn("[001] [2026-01-15T10:00:00.100]", texte)
            self.assertIn("BLOQUER         F01", texte)
            self.assertIn("DEJA_BLOQUE:aucun_changement", texte)
            self.assertIn("VERIFICATION    TOUS", texte)
            self.assertIn("OK:etat_initial_retabli", texte)
            self.assertIn("OK : état initial entièrement rétabli", texte)
            self.assertIn("Intégrité SHA-256  : OK (chaîne valide) — 17 événement(s)", texte)

            charge = json.loads(chemin_json.read_text(encoding="utf-8"))
            self.assertIn("P4 Silent Execution", charge["projet"])
            self.assertIn("fictives", charge["avertissement"])
            self.assertEqual(charge["scenario"]["id"], "C_cas_officiel_F01")
            self.assertEqual(charge["integrite"]["algorithme"], "SHA-256")
            self.assertTrue(charge["integrite"]["chaine_verifiee"])
            self.assertEqual(charge["integrite"]["nb_evenements"], 17)
            self.assertEqual(
                charge["integrite"]["empreinte_finale"],
                charge["evenements"][-1]["empreinte"],
            )
            self.assertEqual(len(charge["evenements"]), 17)
            self.assertTrue(verifier_chaine_journal(charge["evenements"]))
            self.assertEqual(charge["compteurs_initiaux"]["disponibles"], 1)
            self.assertEqual(charge["compteurs_avant"]["disponibles"], 1)
            self.assertEqual(charge["compteurs_apres_blocages"]["bloques"], 1)
            self.assertEqual(charge["compteurs_finaux"]["disponibles"], 1)
            self.assertEqual(charge["compteurs_finaux"]["bloques"], 0)
            self.assertEqual(charge["verdict"], "OK : état initial entièrement rétabli")
            self.assertEqual(charge["evenements"][0]["seq"], 1)

    def test_export_sans_nom_genere_un_nom_horodate(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            chemin_txt, chemin_json = self.sim.exporter_journal(dossier)
            self.assertTrue(chemin_txt.name.startswith("journal_C_cas_officiel_F01_"))
            self.assertTrue(chemin_json.name.startswith("journal_C_cas_officiel_F01_"))
            self.assertEqual(chemin_txt.suffix, ".txt")
            self.assertEqual(chemin_json.suffix, ".json")
            chemin_txt2, _ = self.sim.exporter_journal(dossier, nom_base="autre")
            self.assertTrue(chemin_txt2.exists())

    def test_export_partiel_avant_fin(self) -> None:
        sim = SilentIncidentSimulator(self.scenario, horloge=HorlogeFixe())
        sim.bloquer("F01")
        with tempfile.TemporaryDirectory() as dossier:
            _, chemin_json = sim.exporter_journal(dossier, nom_base="partiel")
            charge = json.loads(chemin_json.read_text(encoding="utf-8"))
            self.assertEqual(len(charge["evenements"]), 1)
            self.assertTrue(charge["integrite"]["chaine_verifiee"])
            self.assertEqual(charge["compteurs_finaux"]["bloques"], 1)
            self.assertIn("non exécutée", charge["verdict"])

    def test_export_journal_vide(self) -> None:
        sim = SilentIncidentSimulator(self.scenario, horloge=HorlogeFixe())
        with tempfile.TemporaryDirectory() as dossier:
            chemin_txt, chemin_json = sim.exporter_journal(dossier, nom_base="vide")
            charge = json.loads(chemin_json.read_text(encoding="utf-8"))
            self.assertEqual(charge["evenements"], [])
            self.assertTrue(charge["integrite"]["chaine_verifiee"])
            self.assertEqual(charge["integrite"]["empreinte_finale"], "GENESE")
            self.assertIn("(journal vide)", chemin_txt.read_text(encoding="utf-8"))

    def test_nom_export_assaini_et_sans_collision(self) -> None:
        scenario = parse_scenario(
            {
                "id": "../../evasion / test",
                "titre": "Évasion",
                "profil": {},
                "fichiers": ["F01"],
            }
        )
        sim = SilentIncidentSimulator(scenario, horloge=HorlogeFixe())
        sim.executer_simulation()
        with tempfile.TemporaryDirectory() as dossier:
            racine = Path(dossier)
            logs = racine / "logs"
            chemin_txt, chemin_json = sim.exporter_journal(
                logs, nom_base="../../evasion / test"
            )
            self.assertEqual(chemin_txt.parent, logs)
            self.assertEqual(chemin_json.parent, logs)
            self.assertEqual(chemin_txt.name, "evasion_test.txt")
            self.assertEqual(chemin_json.name, "evasion_test.json")
            self.assertFalse((racine / "evasion").exists())
            self.assertTrue(chemin_txt.exists())
            charge = json.loads(chemin_json.read_text(encoding="utf-8"))
            self.assertIsNone(charge["scenario"]["source"])
            self.assertTrue(charge["integrite"]["chaine_verifiee"])

            chemin_txt2, chemin_json2 = sim.exporter_journal(
                logs, nom_base="../../evasion / test"
            )
            self.assertEqual(chemin_txt2.name, "evasion_test_2.txt")
            self.assertEqual(chemin_json2.name, "evasion_test_2.json")


if __name__ == "__main__":
    unittest.main()
