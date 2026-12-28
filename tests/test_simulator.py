"""Tests du coeur metier : registre fictif, compteurs, journal, integrite."""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from simulator import (
    CATEGORIES,
    SilentIncidentSimulator,
    charger_scenario,
    parse_scenario,
    verifier_chaine_journal,
)

DOSSIER_SCENARIOS = RACINE / "scenarios"


class HorlogeFixe:
    """Horloge deterministe pour rendre les journaux de test reproductibles."""

    def __init__(self, depart: datetime | None = None) -> None:
        self.courant = depart or datetime(2026, 1, 15, 9, 0, 0)

    def __call__(self) -> datetime:
        self.courant += timedelta(milliseconds=250)
        return self.courant


def scenario_test(
    fichiers: tuple[str, ...] = ("F01",),
    profil: dict[str, list[str]] | None = None,
    tentatives: int = 2,
) -> object:
    donnees = {
        "id": "test",
        "titre": "Scénario de test",
        "profil": profil
        if profil is not None
        else {"identifiants": ["a"], "cookies": ["b"], "historique": ["c"]},
        "fichiers": list(fichiers),
        "tentatives_par_fichier": tentatives,
    }
    return parse_scenario(donnees)


class TestLectureProfil(unittest.TestCase):
    def test_profil_complet(self) -> None:
        sim = SilentIncidentSimulator(charger_scenario(DOSSIER_SCENARIOS / "scenario_A_complet.json"))
        resultat = sim.lire_profil()
        self.assertEqual([c["nom"] for c in resultat["categories"]], list(CATEGORIES))
        self.assertEqual([c["nombre"] for c in resultat["categories"]], [3, 3, 4])
        self.assertTrue(all(c["statut"] == "OK" for c in resultat["categories"]))
        self.assertEqual(resultat["total"], 10)
        self.assertEqual(resultat["total_resultat"], "OK:10_entrees")

        evenements = [e for e in sim.journal if e["action"] == "LIRE_PROFIL"]
        self.assertEqual(len(evenements), 4)
        self.assertEqual(evenements[-1]["id"], "TOTAL")
        self.assertEqual(evenements[-1]["resultat"], "OK:10_entrees")

    def test_categorie_absente(self) -> None:
        sim = SilentIncidentSimulator(
            charger_scenario(DOSSIER_SCENARIOS / "scenario_B_categorie_absente.json")
        )
        resultat = sim.lire_profil()
        par_nom = {c["nom"]: c for c in resultat["categories"]}
        self.assertEqual(par_nom["cookies"]["statut"], "ABSENTE")
        self.assertFalse(par_nom["cookies"]["presente"])
        self.assertEqual(par_nom["cookies"]["nombre"], 0)
        self.assertEqual(par_nom["cookies"]["resultat"], "ABSENTE:0_entree")
        self.assertEqual(par_nom["identifiants"]["nombre"], 2)
        self.assertEqual(par_nom["historique"]["nombre"], 2)
        self.assertEqual(resultat["total"], 4)

        evenement = next(
            e
            for e in sim.journal
            if e["action"] == "LIRE_PROFIL" and e["id"] == "cookies"
        )
        self.assertEqual(evenement["resultat"], "ABSENTE:0_entree")

    def test_categorie_vide(self) -> None:
        sim = SilentIncidentSimulator(
            charger_scenario(DOSSIER_SCENARIOS / "scenario_D_archive_opale_613.json")
        )
        resultat = sim.lire_profil()
        par_nom = {c["nom"]: c for c in resultat["categories"]}
        self.assertEqual(par_nom["historique"]["statut"], "VIDE")
        self.assertTrue(par_nom["historique"]["presente"])
        self.assertEqual(par_nom["historique"]["resultat"], "VIDE:0_entree")
        self.assertEqual(resultat["total"], 3)

    def test_profil_entierement_absent_et_aucun_fichier(self) -> None:
        sim = SilentIncidentSimulator(scenario_test(fichiers=(), profil={}))
        resultat = sim.lire_profil()
        self.assertEqual([c["nom"] for c in resultat["categories"]], list(CATEGORIES))
        self.assertTrue(all(c["statut"] == "ABSENTE" for c in resultat["categories"]))
        self.assertEqual(resultat["total"], 0)
        self.assertEqual(resultat["total_resultat"], "OK:0_entree")
        sim.reinitialiser()
        sim.executer_simulation()
        self.assertTrue(sim.termine)
        self.assertTrue(sim.verdict.startswith("OK"))

    def test_categorie_personnalisee_ajoutee(self) -> None:
        sim = SilentIncidentSimulator(
            scenario_test(profil={"identifiants": ["a"], "favoris": ["x", "y"]})
        )
        resultat = sim.lire_profil()
        self.assertEqual(
            [c["nom"] for c in resultat["categories"]],
            ["identifiants", "cookies", "historique", "favoris"],
        )
        self.assertEqual(resultat["total"], 3)
        self.assertEqual(resultat["categories"][-1]["resultat"], "OK:2_entrees")


class TestBlocageRestauration(unittest.TestCase):
    def test_double_blocage_meme_fichier(self) -> None:
        sim = SilentIncidentSimulator(scenario_test(("F01",)))
        self.assertEqual(sim.compteurs()["disponibles"], 1)
        self.assertEqual(sim.compteurs()["bloques"], 0)

        self.assertEqual(sim.bloquer("F01"), "OK")
        compteurs = sim.compteurs()
        self.assertEqual(
            (compteurs["disponibles"], compteurs["bloques"]), (0, 1)
        )
        self.assertEqual(compteurs["tentatives_blocage"], 1)
        self.assertEqual(compteurs["changements_reels"], 1)
        self.assertEqual(
            sim.journal[-1]["resultat"], "OK:disponible->bloque"
        )

        self.assertEqual(sim.bloquer("F01"), "DEJA_BLOQUE")
        compteurs = sim.compteurs()
        self.assertEqual(
            (compteurs["disponibles"], compteurs["bloques"]), (0, 1)
        )
        self.assertEqual(compteurs["tentatives_blocage"], 2)
        self.assertEqual(compteurs["changements_reels"], 1)
        self.assertEqual(
            sim.journal[-1]["resultat"], "DEJA_BLOQUE:aucun_changement"
        )

        self.assertEqual(sim.restaurer("F01"), "OK")
        compteurs = sim.compteurs()
        self.assertEqual(
            (compteurs["disponibles"], compteurs["bloques"]), (1, 0)
        )
        self.assertEqual(compteurs["restaurations_reelles"], 1)
        self.assertTrue(sim.verifier_restauration())
        self.assertEqual(sim.journal[-1]["resultat"], "OK:etat_initial_retabli")

    def test_identifiant_inconnu(self) -> None:
        sim = SilentIncidentSimulator(scenario_test(("F01",)))
        self.assertEqual(sim.bloquer("INCONNU"), "ECHEC")
        self.assertEqual(sim.etats, {"F01": "disponible"})
        compteurs = sim.compteurs()
        self.assertEqual(compteurs["bloques"], 0)
        self.assertEqual(compteurs["tentatives_blocage"], 1)
        self.assertEqual(compteurs["changements_reels"], 0)
        self.assertEqual(sim.journal[-1]["resultat"], "ECHEC:identifiant_inconnu")
        self.assertEqual(sim.restaurer("INCONNU"), "ECHEC")
        self.assertEqual(sim.journal[-1]["action"], "RESTAURER")

    def test_restaurer_deja_disponible(self) -> None:
        sim = SilentIncidentSimulator(scenario_test(("F01",)))
        self.assertEqual(sim.restaurer("F01"), "DEJA_DISPONIBLE")
        self.assertEqual(sim.etats, {"F01": "disponible"})
        self.assertEqual(sim.compteurs()["restaurations_reelles"], 0)
        self.assertEqual(
            sim.journal[-1]["resultat"], "DEJA_DISPONIBLE:aucun_changement"
        )

    def test_restaurer_tout(self) -> None:
        sim = SilentIncidentSimulator(scenario_test(("F01", "F02")))
        sim.bloquer("F01")
        self.assertEqual(sim.restaurer_tout(), ["OK", "DEJA_DISPONIBLE"])
        self.assertEqual(sim.compteurs()["bloques"], 0)
        self.assertTrue(sim.verifier_restauration())

    def test_etat_initial_est_une_copie_independante(self) -> None:
        sim = SilentIncidentSimulator(scenario_test(("F01",)))
        sim.bloquer("F01")
        self.assertEqual(sim.etat_initial, {"F01": "disponible"})
        self.assertEqual(sim.etats, {"F01": "bloque"})
        copie = sim.etats
        copie["F01"] = "disponible"
        self.assertEqual(sim.etats, {"F01": "bloque"})

    def test_tentatives_parametrables(self) -> None:
        sim = SilentIncidentSimulator(
            scenario_test(("F01", "F02"), tentatives=3)
        )
        sim.executer_simulation()
        resultats = [e["resultat"] for e in sim.journal if e["action"] == "BLOQUER"]
        self.assertEqual(len(resultats), 6)
        self.assertEqual(resultats.count("OK:disponible->bloque"), 2)
        self.assertEqual(resultats.count("DEJA_BLOQUE:aucun_changement"), 4)
        self.assertEqual(sim.compteurs()["changements_reels"], 2)


class TestSimulationComplete(unittest.TestCase):
    def setUp(self) -> None:
        self.scenario_a = charger_scenario(DOSSIER_SCENARIOS / "scenario_A_complet.json")
        self.scenario_c = charger_scenario(DOSSIER_SCENARIOS / "scenario_C_cas_officiel_F01.json")
        self.scenario_b = charger_scenario(DOSSIER_SCENARIOS / "scenario_B_categorie_absente.json")

    def test_scenario_a_complet(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_a, horloge=HorlogeFixe())
        sim.executer_simulation()

        self.assertTrue(sim.termine)
        self.assertEqual(sim.verdict, "OK : état initial entièrement rétabli")
        self.assertEqual(sim.etats, sim.etat_initial)
        self.assertTrue(all(e == "disponible" for e in sim.etats.values()))

        compteurs = sim.compteurs()
        self.assertEqual(compteurs["disponibles"], 3)
        self.assertEqual(compteurs["bloques"], 0)
        self.assertEqual(compteurs["tentatives_blocage"], 6)
        self.assertEqual(compteurs["changements_reels"], 3)
        self.assertEqual(compteurs["restaurations_reelles"], 3)

        journal = sim.journal
        self.assertEqual(len(journal), 27)
        actions = [e["action"] for e in journal]
        self.assertEqual(actions.count("SIMULATION_START"), 1)
        self.assertEqual(actions.count("SIMULATION_END"), 1)
        self.assertEqual(actions.count("ETAT_INITIAL"), 3)
        self.assertEqual(actions.count("ETAT_FINAL"), 3)
        self.assertEqual(actions.count("COMPTEURS"), 3)
        self.assertEqual(actions.count("LIRE_PROFIL"), 4)
        self.assertEqual(actions.count("BLOQUER"), 6)
        self.assertEqual(actions.count("RESTAURER"), 3)
        self.assertEqual(actions.count("BILAN"), 2)
        self.assertEqual(actions.count("VERIFICATION"), 1)

        verifications = [e for e in journal if e["action"] == "VERIFICATION"]
        self.assertEqual(verifications[0]["resultat"], "OK:etat_initial_retabli")
        self.assertEqual(journal[0]["action"], "SIMULATION_START")
        self.assertEqual(journal[-1]["action"], "SIMULATION_END")
        self.assertEqual(journal[-1]["resultat"], "OK:incident_simule_et_restaure")
        self.assertTrue(verifier_chaine_journal(journal))

    def test_cas_officiel_f01(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_c, horloge=HorlogeFixe())
        sim.executer_simulation()
        journal = sim.journal

        blocages = [e for e in journal if e["action"] == "BLOQUER"]
        self.assertEqual(
            [e["resultat"] for e in blocages],
            ["OK:disponible->bloque", "DEJA_BLOQUE:aucun_changement"],
        )
        self.assertTrue(all(e["id"] == "F01" for e in blocages))
        apres_blocages = next(
            e
            for e in journal
            if e["action"] == "COMPTEURS" and e["id"] == "APRES_BLOCAGES"
        )
        self.assertEqual(apres_blocages["resultat"], "disponibles=0;bloques=1")
        bilan = next(
            e
            for e in journal
            if e["action"] == "BILAN" and e["id"] == "BLOCAGES"
        )
        self.assertEqual(
            bilan["resultat"],
            "tentatives=2;changements_reels=1;fichiers_bloques=1",
        )
        restauration = next(e for e in journal if e["action"] == "RESTAURER")
        self.assertEqual(restauration["resultat"], "OK:bloque->disponible")
        self.assertEqual(
            next(
                e for e in journal if e["action"] == "COMPTEURS" and e["id"] == "AVANT"
            )["resultat"],
            "disponibles=1;bloques=0",
        )
        self.assertEqual(
            next(
                e
                for e in journal
                if e["action"] == "COMPTEURS" and e["id"] == "APRES_RESTAURATION"
            )["resultat"],
            "disponibles=1;bloques=0",
        )
        self.assertEqual(sim.compteurs()["tentatives_blocage"], 2)
        self.assertEqual(sim.compteurs()["changements_reels"], 1)
        self.assertTrue(sim.verdict.startswith("OK"))

    def test_scenario_b_categorie_absente(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_b, horloge=HorlogeFixe())
        sim.executer_simulation()
        self.assertTrue(sim.verdict.startswith("OK"))
        self.assertEqual(sim.compteurs()["changements_reels"], 2)
        self.assertEqual(sim.compteurs()["tentatives_blocage"], 4)
        self.assertTrue(
            any(
                e["action"] == "LIRE_PROFIL"
                and e["id"] == "cookies"
                and e["resultat"] == "ABSENTE:0_entree"
                for e in sim.journal
            )
        )
        self.assertEqual(sim.etats, {"F01": "disponible", "F02": "disponible"})

    def test_plan_et_execution_complete_equivalents(self) -> None:
        sim1 = SilentIncidentSimulator(self.scenario_a, horloge=HorlogeFixe())
        sim1.executer_simulation()
        sim2 = SilentIncidentSimulator(self.scenario_a, horloge=HorlogeFixe())
        for _, action in sim2.plan_simulation():
            action()
        self.assertEqual(sim1.journal, sim2.journal)
        self.assertEqual(sim1.verdict, sim2.verdict)

    def test_compteurs_pendant_les_blocages(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_a, horloge=HorlogeFixe())
        sim.demarrer()
        sim.enregistrer_etat_initial()
        sim.enregistrer_compteurs("AVANT")
        sim.lire_profil()
        sim.bloquer("F01")
        sim.bloquer("F01")
        sim.bloquer("F02")
        compteurs = sim.compteurs()
        self.assertEqual(compteurs["disponibles"], 1)
        self.assertEqual(compteurs["bloques"], 2)
        self.assertEqual(compteurs["tentatives_blocage"], 3)
        self.assertEqual(compteurs["changements_reels"], 2)
        self.assertEqual(
            sim.etats,
            {"F01": "bloque", "F02": "bloque", "archive_opale_613.txt": "disponible"},
        )

    def test_execution_double_refusee_puis_reinitialisation(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_c, horloge=HorlogeFixe())
        sim.executer_simulation()
        with self.assertRaises(RuntimeError):
            sim.executer_simulation()
        sim.reinitialiser()
        self.assertEqual(sim.journal, [])
        self.assertFalse(sim.termine)
        self.assertIsNone(sim.verdict)
        self.assertEqual(sim.compteurs()["disponibles"], 1)
        sim.executer_simulation()
        self.assertTrue(sim.termine)

    def test_journal_structure_et_horodatage(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_c, horloge=HorlogeFixe())
        sim.executer_simulation()
        journal = sim.journal
        self.assertEqual([e["seq"] for e in journal], list(range(1, len(journal) + 1)))
        attendus = {"seq", "heure", "action", "id", "resultat", "precedent", "empreinte"}
        for indice, evenement in enumerate(journal):
            self.assertEqual(set(evenement.keys()), attendus)
            self.assertEqual(len(evenement["empreinte"]), 64)
            int(evenement["empreinte"], 16)
            datetime.fromisoformat(evenement["heure"])
            if indice == 0:
                self.assertEqual(evenement["precedent"], "GENESE")
            else:
                self.assertEqual(evenement["precedent"], journal[indice - 1]["empreinte"])

    def test_empreinte_changee_si_le_contenu_change(self) -> None:
        sim = SilentIncidentSimulator(self.scenario_c, horloge=HorlogeFixe())
        sim.executer_simulation()
        journal = sim.journal
        self.assertTrue(verifier_chaine_journal(journal))

        alteration = [dict(e) for e in journal]
        alteration[7]["resultat"] = "OK:disponible->bloque_modifie"
        self.assertFalse(verifier_chaine_journal(alteration))

        suppression = journal[:5] + journal[6:]
        self.assertFalse(verifier_chaine_journal(suppression))

        reordonne = journal[:8] + [journal[9], journal[8]] + journal[10:]
        self.assertFalse(verifier_chaine_journal(reordonne))

        premier = [dict(e) for e in journal]
        premier[0]["precedent"] = "AUTRE"
        self.assertFalse(verifier_chaine_journal(premier))
        self.assertTrue(verifier_chaine_journal([]))


if __name__ == "__main__":
    unittest.main()
