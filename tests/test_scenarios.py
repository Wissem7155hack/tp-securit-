"""Tests de chargement et de validation des scenarios fictifs JSON."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from simulator import (
    FichierFictif,
    ScenarioError,
    charger_scenario,
    charger_scenarios,
    parse_scenario,
)

DOSSIER_SCENARIOS = RACINE / "scenarios"


def scenario_valide() -> dict:
    return {
        "id": "X",
        "titre": "Scénario X",
        "description": "Description fictive",
        "profil": {"identifiants": ["alice_fictif"], "cookies": [], "historique": ["site.test"]},
        "fichiers": ["F01"],
        "tentatives_par_fichier": 2,
    }


class TestScenariosFournis(unittest.TestCase):
    def test_les_quatre_scenarios_sont_charges(self) -> None:
        scenarios, erreurs = charger_scenarios(DOSSIER_SCENARIOS)
        self.assertEqual(erreurs, [])
        self.assertEqual(len(scenarios), 4)
        self.assertEqual(
            {s.identifiant for s in scenarios},
            {
                "A_complet",
                "B_categorie_absente",
                "C_cas_officiel_F01",
                "D_archive_opale_613",
            },
        )
        for scenario in scenarios:
            self.assertTrue(scenario.source.endswith(".json"))

    def test_contenu_scenario_b(self) -> None:
        scenario = charger_scenario(DOSSIER_SCENARIOS / "scenario_B_categorie_absente.json")
        self.assertNotIn("cookies", scenario.profil)
        self.assertEqual(len(scenario.profil["identifiants"]), 2)
        self.assertEqual(len(scenario.profil["historique"]), 2)
        self.assertEqual(
            [f.identifiant for f in scenario.fichiers], ["F01", "F02"]
        )

    def test_contenu_scenario_c_et_d(self) -> None:
        c = charger_scenario(DOSSIER_SCENARIOS / "scenario_C_cas_officiel_F01.json")
        d = charger_scenario(DOSSIER_SCENARIOS / "scenario_D_archive_opale_613.json")
        self.assertEqual([f.identifiant for f in c.fichiers], ["F01"])
        self.assertEqual(c.tentatives_par_fichier, 2)
        self.assertEqual(
            [f.identifiant for f in d.fichiers], ["archive_opale_613.txt"]
        )
        self.assertEqual(d.profil["historique"], ())


class TestValidationJson(unittest.TestCase):
    def test_scenario_valide(self) -> None:
        scenario = parse_scenario(scenario_valide())
        self.assertEqual(scenario.identifiant, "X")
        self.assertEqual(scenario.fichiers, (FichierFictif("F01"),))
        self.assertEqual(scenario.profil["cookies"], ())
        self.assertEqual(scenario.tentatives_par_fichier, 2)

    def test_tentatives_par_defaut(self) -> None:
        donnees = scenario_valide()
        del donnees["tentatives_par_fichier"]
        self.assertEqual(parse_scenario(donnees).tentatives_par_fichier, 2)

    def test_champs_obligatoires_manquants(self) -> None:
        for champ in ("id", "titre", "profil", "fichiers"):
            donnees = scenario_valide()
            del donnees[champ]
            with self.subTest(champ=champ):
                with self.assertRaisesRegex(ScenarioError, "manquants"):
                    parse_scenario(donnees)

    def test_non_objet(self) -> None:
        with self.assertRaisesRegex(ScenarioError, "objet JSON"):
            parse_scenario(["pas", "un", "objet"])

    def test_champs_vides(self) -> None:
        for champ in ("id", "titre"):
            donnees = scenario_valide()
            donnees[champ] = "   "
            with self.subTest(champ=champ):
                with self.assertRaisesRegex(ScenarioError, "non vide"):
                    parse_scenario(donnees)

    def test_profil_invalide(self) -> None:
        for profil in ([], "texte", {"cookies": "pas une liste"}, {"cookies": [123]}, {"": ["x"]}):
            donnees = scenario_valide()
            donnees["profil"] = profil
            with self.subTest(profil=profil):
                with self.assertRaises(ScenarioError):
                    parse_scenario(donnees)

    def test_fichiers_invalides(self) -> None:
        cas = [
            "pas une liste",
            [123],
            [{"description": "sans id"}],
            ["F01", "F01"],
            [{"id": ""}],
        ]
        for fichiers in cas:
            donnees = scenario_valide()
            donnees["fichiers"] = fichiers
            with self.subTest(fichiers=fichiers):
                with self.assertRaises(ScenarioError):
                    parse_scenario(donnees)

    def test_fichier_objet_et_chaine(self) -> None:
        donnees = scenario_valide()
        donnees["fichiers"] = [
            {
                "id": "archive_opale_613.txt",
                "description": "Archive fictive",
                "contenu": "aperçu fictif",
            },
            "F02",
        ]
        scenario = parse_scenario(donnees)
        self.assertEqual(len(scenario.fichiers), 2)
        self.assertEqual(
            scenario.fichiers[0],
            FichierFictif("archive_opale_613.txt", "Archive fictive", "aperçu fictif"),
        )
        self.assertEqual(scenario.fichiers[1], FichierFictif("F02"))

    def test_tentatives_invalides(self) -> None:
        for valeur in (0, 21, -1, "2", 2.5, True, None):
            donnees = scenario_valide()
            donnees["tentatives_par_fichier"] = valeur
            with self.subTest(valeur=valeur):
                with self.assertRaises(ScenarioError):
                    parse_scenario(donnees)

    def test_categorie_avec_espaces_normalisee(self) -> None:
        donnees = scenario_valide()
        donnees["profil"] = {" cookies ": ["c1"]}
        scenario = parse_scenario(donnees)
        self.assertIn("cookies", scenario.profil)

    def test_description_non_chaine(self) -> None:
        donnees = scenario_valide()
        donnees["description"] = 42
        with self.assertRaises(ScenarioError):
            parse_scenario(donnees)


class TestChargementFichiers(unittest.TestCase):
    def test_charger_json_invalide(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "mauvais.json"
            chemin.write_text("{ pas du json", encoding="utf-8")
            with self.assertRaisesRegex(ScenarioError, "JSON invalide"):
                charger_scenario(chemin)

    def test_charger_fichier_introuvable(self) -> None:
        with self.assertRaisesRegex(ScenarioError, "Impossible de lire"):
            charger_scenario(Path("fichier_inexistant_xyz.json"))

    def test_charger_dossier_avec_un_invalide(self) -> None:
        with tempfile.TemporaryDirectory() as dossier:
            dossier_path = Path(dossier)
            (dossier_path / "bon.json").write_text(
                json.dumps(scenario_valide()), encoding="utf-8"
            )
            (dossier_path / "mauvais.json").write_text("[]", encoding="utf-8")
            (dossier_path / "ignore.txt").write_text("x", encoding="utf-8")
            scenarios, erreurs = charger_scenarios(dossier_path)
            self.assertEqual([s.identifiant for s in scenarios], ["X"])
            self.assertEqual(len(erreurs), 1)
            self.assertIn("mauvais.json", erreurs[0])

    def test_dossier_inexistant(self) -> None:
        scenarios, erreurs = charger_scenarios(Path("dossier_inexistant_xyz"))
        self.assertEqual(scenarios, [])
        self.assertEqual(len(erreurs), 1)


if __name__ == "__main__":
    unittest.main()
