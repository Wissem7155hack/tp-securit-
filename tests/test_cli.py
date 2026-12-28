"""Tests de la ligne de commande (execution sans interface graphique)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
CLI = RACINE / "cli.py"


def lancer_cli(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *arguments],
        cwd=str(RACINE),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


class TestCli(unittest.TestCase):
    def test_liste_des_scenarios(self) -> None:
        resultat = lancer_cli("--list")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertIn("A_complet", resultat.stdout)
        self.assertIn("B_categorie_absente", resultat.stdout)
        self.assertIn("C_cas_officiel_F01", resultat.stdout)
        self.assertIn("D_archive_opale_613", resultat.stdout)

    def test_scenario_officiel_et_export(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            resultat = lancer_cli(
                "--scenario",
                "scenarios/scenario_C_cas_officiel_F01.json",
                "--silencieux",
                "--export",
                dossier,
            )
            self.assertEqual(resultat.returncode, 0, resultat.stderr)
            self.assertIn("Verdict              : OK : état initial entièrement rétabli", resultat.stdout)
            self.assertIn("Intégrité SHA-256  : OK (chaîne valide) — 17 événement(s)", resultat.stdout)
            self.assertIn("Tentatives / effets  : 2 tentative(s) → 1 changement(s) réel(s)", resultat.stdout)
            txt = Path(dossier) / "journal_C_cas_officiel_F01.txt"
            js = Path(dossier) / "journal_C_cas_officiel_F01.json"
            self.assertTrue(txt.exists())
            self.assertTrue(js.exists())
            charge = json.loads(js.read_text(encoding="utf-8"))
            self.assertTrue(charge["integrite"]["chaine_verifiee"])
            self.assertEqual(len(charge["evenements"]), 17)

    def test_scenario_inconnu(self) -> None:
        resultat = lancer_cli("--scenario", "scenarios/inexistant.json")
        self.assertEqual(resultat.returncode, 2)
        self.assertIn("Erreur de scénario", resultat.stderr)

    def test_scenario_json_invalide(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "cassee.json"
            chemin.write_text("{}", encoding="utf-8")
            resultat = lancer_cli("--scenario", str(chemin))
            self.assertEqual(resultat.returncode, 2)
            self.assertIn("Champs obligatoires manquants", resultat.stderr)

    def test_tous_les_scenarios(self) -> None:
        resultat = lancer_cli("--all", "--silencieux")
        self.assertEqual(resultat.returncode, 0, resultat.stderr)
        self.assertEqual(resultat.stdout.count("Verdict              : OK"), 4)
        self.assertIn("cookies=ABSENTE:0_entree", resultat.stdout)
        self.assertIn("historique=VIDE:0_entree", resultat.stdout)


if __name__ == "__main__":
    unittest.main()
