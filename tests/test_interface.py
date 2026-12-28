"""Test de fumee de l'interface Tkinter (ignore si aucun affichage)."""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

try:
    import tkinter as tk

    from app import Application
except Exception:  # pragma: no cover - environnement sans Tkinter
    tk = None  # type: ignore[assignment]
    Application = None  # type: ignore[assignment,misc]


@unittest.skipIf(tk is None or Application is None, "Tkinter indisponible")
class TestInterface(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Pas d'affichage disponible : {exc}")
        self.root.withdraw()
        self.app = Application(self.root)
        self.app.DELAI_ETAPE_MS = 1
        self.root.update()

    def tearDown(self) -> None:
        try:
            self.app.fermer()
        except tk.TclError:
            pass

    def pomper_jusqua_fin(self, limite: float = 10.0) -> None:
        debut = time.monotonic()
        while self.app._en_cours and time.monotonic() - debut < limite:
            self.root.update()
            time.sleep(0.002)
        self.root.update()
        self.assertFalse(self.app._en_cours, "La simulation ne s'est pas terminee a temps")

    def tester_calculatrice(self) -> None:
        for touche in ("1", "2", "+", "7", "="):
            self.app._appuyer_calculatrice(touche)
        self.assertEqual(self.app.var_affichage.get(), "19")
        self.assertEqual(self.app.calculatrice.message, "12+7 = 19")
        for touche in ("C", "1", "/", "0", "="):
            self.app._appuyer_calculatrice(touche)
        self.assertEqual(self.app.var_affichage.get(), "Erreur")
        self.app._appuyer_calculatrice("C")
        self.assertEqual(self.app.var_affichage.get(), "0")

    def test_calculatrice_simple_16_touches(self) -> None:
        self.assertEqual(
            self.app.touches_calculatrice,
            ["7", "8", "9", "÷", "4", "5", "6", "×", "1", "2", "3", "−", "0", "C", "=", "+"],
        )
        for touche in ("9", "*", "9", "="):
            self.app._appuyer_calculatrice(touche)
        self.assertEqual(self.app.var_affichage.get(), "81")
        self.app._appuyer_calculatrice("C")
        self.assertEqual(self.app.var_affichage.get(), "0")

    def test_chargement_et_scenarios(self) -> None:
        self.assertEqual(len(self.app._libelles), 4)
        self.assertEqual(self.app.combo_scenario.get(), "A · Profil complet")
        prediction = self.app.var_prediction.get()
        self.assertIn("10 entrées", prediction)
        self.assertIn("6 tentatives", prediction)
        self.assertIn("3 fichiers bloqués", prediction)

        self.app.combo_scenario.set("B · Catégorie absente")
        self.app._scenario_selectionne()
        self.assertIn("cookies absent", self.app.var_prediction.get())
        self.assertIn("4 entrées", self.app.var_prediction.get())

        self.app.combo_scenario.set("D · Cas inédit archive_opale_613.txt")
        self.app._scenario_selectionne()
        self.assertIn("historique 0 (vide)", self.app.var_prediction.get())
        self.assertIn("archive_opale_613.txt", self.app._cartes)

    def test_calculatrice_et_simulation_officielle(self) -> None:
        self.tester_calculatrice()

        self.app.combo_scenario.set("C · Cas officiel F01")
        self.app._scenario_selectionne()
        self.app.lancer_simulation()
        self.pomper_jusqua_fin()

        self.assertTrue(self.app.simulateur.termine)
        self.assertEqual(len(self.app.tableau_journal.get_children()), 17)
        self.assertIn("état initial entièrement rétabli", self.app.var_verdict.get())
        self.assertIn("1 fichier disponible", self.app.var_verdict.get())
        self.assertIn("0 fichier bloqué", self.app.var_verdict.get())
        self.assertIn("Chaîne SHA-256 valide", self.app.var_integrite.get())
        self.assertEqual(self.app._tuiles["disponibles"]["valeur"].cget("text"), "1 / 1")
        self.assertEqual(self.app._tuiles["bloques"]["valeur"].cget("text"), "0")
        self.assertEqual(self.app._tuiles["tentatives"]["valeur"].cget("text"), "2 / 1")
        self.assertEqual(self.app._cartes["F01"]["badge"].cget("text"), "DISPONIBLE")
        self.assertEqual(str(self.app.bouton_exporter.cget("state")), "normal")

        with tempfile.TemporaryDirectory() as dossier:
            with mock.patch("app.DOSSIER_LOGS", Path(dossier)):
                self.app.exporter_journal()
            self.assertIn("Exporté : logs/", self.app.var_export.get())
            fichiers = list(Path(dossier).glob("journal_C_cas_officiel_F01_*.txt"))
            self.assertEqual(len(fichiers), 1)
            self.assertTrue(fichiers[0].exists())

    def test_simulation_a_et_couleurs_cartes(self) -> None:
        self.app.DELAI_ETAPE_MS = 30
        self.app.lancer_simulation()
        # Apres le chargement du profil et les premieres tentatives, F01 doit etre rouge.
        debut = time.monotonic()
        vu_bloque = False
        while self.app._en_cours and time.monotonic() - debut < 10:
            self.root.update()
            if self.app._cartes["F01"]["badge"].cget("text") == "BLOQUÉ":
                vu_bloque = True
            time.sleep(0.002)
        self.assertTrue(vu_bloque, "L'etat BLOQUE n'a jamais ete affiche")
        self.assertIn("3 fichiers disponibles", self.app.var_verdict.get())
        self.assertIn("journal intègre (27 événements)", self.app.var_verdict.get())
        self.assertEqual(len(self.app.tableau_journal.get_children()), 27)

    def test_reinitialisation_vide_le_journal(self) -> None:
        self.app.combo_scenario.set("C · Cas officiel F01")
        self.app._scenario_selectionne()
        self.app.lancer_simulation()
        self.pomper_jusqua_fin()
        self.assertGreater(len(self.app.tableau_journal.get_children()), 0)
        self.app.reinitialiser_simulation()
        self.assertEqual(len(self.app.tableau_journal.get_children()), 0)
        self.assertEqual(self.app.var_affichage.get(), "0")
        self.assertEqual(str(self.app.bouton_exporter.cget("state")), "disabled")
        self.assertIn("Prêt", self.app.var_statut.get())


if __name__ == "__main__":
    unittest.main()
