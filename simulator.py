"""Coeur metier du mini-projet P4 - Silent Execution.

Tout est FICTIF et reste EN MEMOIRE :
- aucun fichier reel n'est lu, chiffre ou modifie ;
- aucun profil navigateur reel n'est consulte ;
- seuls les journaux exportes sont ecrits sur disque.

Le module ne depend pas de Tkinter : il est utilisable depuis l'interface,
la ligne de commande et les tests automatises.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

CATEGORIES = ("identifiants", "cookies", "historique")
ETAT_DISPONIBLE = "disponible"
ETAT_BLOQUE = "bloque"
ETATS_VALIDES = (ETAT_DISPONIBLE, ETAT_BLOQUE)
GENESE = "GENESE"
ALGORITHME_INTEGRITE = "SHA-256"
TENTATIVES_MIN = 1
TENTATIVES_MAX = 20


class ScenarioError(ValueError):
    """Scénario fictif invalide ou illisible."""


@dataclass(frozen=True)
class FichierFictif:
    """Description d'un fichier fictif present dans le registre en memoire."""

    identifiant: str
    description: str = ""
    contenu: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.identifiant, str) or not self.identifiant.strip():
            raise ScenarioError("Chaque fichier fictif doit avoir un identifiant non vide.")
        if len(self.identifiant) > 120:
            raise ScenarioError("Identifiant de fichier trop long (120 caractères maximum).")
        for nom, valeur in (("description", self.description), ("contenu", self.contenu)):
            if not isinstance(valeur, str):
                raise ScenarioError(
                    f"Le champ '{nom}' du fichier {self.identifiant!r} doit être une chaîne."
                )


@dataclass(frozen=True)
class Scenario:
    """Scenario fictif charge depuis un fichier JSON ou importe dans l'interface."""

    identifiant: str
    titre: str
    description: str
    profil: dict[str, tuple[str, ...]]
    fichiers: tuple[FichierFictif, ...]
    tentatives_par_fichier: int = 2
    source: str | None = None


def _chaine_non_vide(valeur: Any, champ: str) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise ScenarioError(f"Le champ '{champ}' doit être une chaîne non vide.")
    return valeur.strip()


def parse_scenario(donnees: Any, source: str | None = None) -> Scenario:
    """Valide un objet JSON et construit un Scenario immuable."""

    if not isinstance(donnees, dict):
        raise ScenarioError("Le scénario doit être un objet JSON.")

    manquants = [cle for cle in ("id", "titre", "profil", "fichiers") if cle not in donnees]
    if manquants:
        raise ScenarioError("Champs obligatoires manquants : " + ", ".join(manquants))

    identifiant = _chaine_non_vide(donnees["id"], "id")
    titre = _chaine_non_vide(donnees["titre"], "titre")

    description = donnees.get("description", "")
    if not isinstance(description, str):
        raise ScenarioError("Le champ 'description' doit être une chaîne.")

    profil_brut = donnees["profil"]
    if not isinstance(profil_brut, dict):
        raise ScenarioError(
            "Le champ 'profil' doit être un objet JSON (catégorie -> liste d'entrées fictives)."
        )

    profil: dict[str, tuple[str, ...]] = {}
    for categorie_brute, entrees in profil_brut.items():
        if not isinstance(categorie_brute, str) or not categorie_brute.strip():
            raise ScenarioError("Chaque catégorie du profil doit avoir un nom non vide.")
        categorie = categorie_brute.strip()
        if categorie in profil:
            raise ScenarioError(f"Catégorie en double dans le profil : {categorie!r}.")
        if not isinstance(entrees, list):
            raise ScenarioError(
                f"La catégorie '{categorie}' doit être une liste d'entrées fictives."
            )
        for entree in entrees:
            if not isinstance(entree, str):
                raise ScenarioError(
                    f"Les entrées de la catégorie '{categorie}' doivent être des chaînes."
                )
        profil[categorie] = tuple(entrees)

    fichiers_bruts = donnees["fichiers"]
    if not isinstance(fichiers_bruts, list):
        raise ScenarioError("Le champ 'fichiers' doit être une liste.")

    fichiers: list[FichierFictif] = []
    vus: set[str] = set()
    for element in fichiers_bruts:
        if isinstance(element, str):
            fichier = FichierFictif(element)
        elif isinstance(element, dict):
            if "id" not in element:
                raise ScenarioError("Un fichier fictif décrit par un objet doit contenir 'id'.")
            fichier = FichierFictif(
                element["id"],
                element.get("description", ""),
                element.get("contenu", ""),
            )
        else:
            raise ScenarioError(
                "Un fichier fictif doit être une chaîne ou un objet JSON contenant 'id'."
            )
        if fichier.identifiant in vus:
            raise ScenarioError(f"Identifiant de fichier en double : {fichier.identifiant!r}.")
        vus.add(fichier.identifiant)
        fichiers.append(fichier)

    tentatives = donnees.get("tentatives_par_fichier", 2)
    if (
        isinstance(tentatives, bool)
        or not isinstance(tentatives, int)
        or not (TENTATIVES_MIN <= tentatives <= TENTATIVES_MAX)
    ):
        raise ScenarioError(
            f"'tentatives_par_fichier' doit être un entier entre {TENTATIVES_MIN} et {TENTATIVES_MAX}."
        )

    return Scenario(
        identifiant=identifiant,
        titre=titre,
        description=description,
        profil=profil,
        fichiers=tuple(fichiers),
        tentatives_par_fichier=tentatives,
        source=source,
    )


def charger_scenario(chemin: str | Path) -> Scenario:
    """Charge et valide un scenario fictif depuis un fichier JSON UTF-8."""

    chemin = Path(chemin)
    try:
        texte = chemin.read_text(encoding="utf-8")
    except OSError as exc:
        raise ScenarioError(f"Impossible de lire le scénario '{chemin}' : {exc}") from exc
    try:
        donnees = json.loads(texte)
    except json.JSONDecodeError as exc:
        raise ScenarioError(
            f"JSON invalide dans '{chemin.name}' "
            f"(ligne {exc.lineno}, colonne {exc.colno}) : {exc.msg}"
        ) from exc
    return parse_scenario(donnees, source=chemin.name)


def charger_scenarios(dossier: str | Path) -> tuple[list[Scenario], list[str]]:
    """Charge tous les scenarios *.json d'un dossier.

    Retourne (scenarios_valides, messages_erreurs) sans s'arreter sur un fichier invalide.
    """

    dossier = Path(dossier)
    scenarios: list[Scenario] = []
    erreurs: list[str] = []
    if not dossier.is_dir():
        return scenarios, [f"Dossier de scénarios introuvable : {dossier}"]
    for chemin in sorted(dossier.glob("*.json")):
        try:
            scenarios.append(charger_scenario(chemin))
        except ScenarioError as exc:
            erreurs.append(f"{chemin.name} : {exc}")
    return scenarios, erreurs


def _libelle_entrees(nombre: int) -> str:
    return f"{nombre}_entree" + ("s" if nombre > 1 else "")


def _charge_a_signature(charge: dict[str, Any]) -> bytes:
    return json.dumps(
        charge,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _calculer_empreinte(charge: dict[str, Any]) -> str:
    return hashlib.sha256(_charge_a_signature(charge)).hexdigest()


CHAMPS_EMPREINTE = ("seq", "heure", "action", "id", "resultat", "precedent")


def verifier_chaine_journal(evenements: Sequence[dict[str, Any]]) -> bool:
    """Verifie la chaine d'integrite SHA-256 d'un journal exporte ou en memoire.

    Chaque evenement contient l'empreinte de l'evenement precedent ('precedent'),
    ce qui rend toute modification, suppression ou reordonnancement detectable.
    Un journal vide est considere comme valide (chaine triviale).
    """

    precedent = GENESE
    for sequence_attendue, evenement in enumerate(evenements, start=1):
        if not isinstance(evenement, dict):
            return False
        if evenement.get("seq") != sequence_attendue:
            return False
        if evenement.get("precedent") != precedent:
            return False
        charge = {cle: evenement.get(cle) for cle in CHAMPS_EMPREINTE}
        if any(valeur is None for valeur in charge.values()):
            return False
        if evenement.get("empreinte") != _calculer_empreinte(charge):
            return False
        precedent = evenement["empreinte"]
    return True


class SilentIncidentSimulator:
    """Simulateur en memoire d'un incident de type rancongiciel (100 % fictif).

    Le registre ne contient que des identifiants fictifs et leur etat
    ('disponible' ou 'bloque'). Les operations sont idempotentes :
    bloquer deux fois le meme fichier ne compte qu'un seul fichier distinct.
    """

    def __init__(
        self,
        scenario: Scenario,
        horloge: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(scenario, Scenario):
            raise TypeError("Le simulateur attend un objet Scenario.")
        self._scenario = scenario
        self._horloge = horloge or datetime.now
        self.reinitialiser()

    # ------------------------------------------------------------------ etat

    @property
    def scenario(self) -> Scenario:
        return self._scenario

    @property
    def profil(self) -> dict[str, tuple[str, ...]]:
        return {categorie: tuple(entrees) for categorie, entrees in self._scenario.profil.items()}

    @property
    def fichiers(self) -> tuple[FichierFictif, ...]:
        return self._scenario.fichiers

    @property
    def etats(self) -> dict[str, str]:
        return dict(self._etats)

    @property
    def etat_initial(self) -> dict[str, str]:
        return dict(self._etat_initial)

    @property
    def journal(self) -> list[dict[str, Any]]:
        return [dict(evenement) for evenement in self._journal]

    @property
    def verdict(self) -> str | None:
        return self._verdict

    @property
    def termine(self) -> bool:
        return self._termine

    @property
    def verification_ok(self) -> bool | None:
        return self._verification_ok

    @property
    def empreinte_finale(self) -> str:
        if not self._journal:
            return GENESE
        return self._journal[-1]["empreinte"]

    def reinitialiser(self) -> "SilentIncidentSimulator":
        """Remet le registre, les compteurs et le journal a l'etat initial."""

        self._etats: dict[str, str] = {
            fichier.identifiant: ETAT_DISPONIBLE for fichier in self._scenario.fichiers
        }
        self._etat_initial = dict(self._etats)
        self._journal: list[dict[str, Any]] = []
        self._sequence = 0
        self._empreinte_precedente = GENESE
        self._termine = False
        self._verdict: str | None = None
        self._verification_ok: bool | None = None
        self._compteurs_initiaux = self.compteurs()
        self._compteurs_avant: dict[str, int] | None = None
        self._compteurs_apres_blocages: dict[str, int] | None = None
        self._compteurs_finaux: dict[str, int] | None = None
        return self

    # ------------------------------------------------------------- journal

    def _journaliser(self, action: str, identifiant: str, resultat: str) -> dict[str, Any]:
        self._sequence += 1
        heure = self._horloge().isoformat(timespec="milliseconds")
        charge = {
            "seq": self._sequence,
            "heure": heure,
            "action": action,
            "id": identifiant,
            "resultat": resultat,
            "precedent": self._empreinte_precedente,
        }
        empreinte = _calculer_empreinte(charge)
        evenement = {**charge, "empreinte": empreinte}
        self._journal.append(evenement)
        self._empreinte_precedente = empreinte
        return evenement

    # ----------------------------------------------------------- operations

    def demarrer(self) -> dict[str, Any]:
        """Journalise le debut de la simulation."""

        return self._journaliser(
            "SIMULATION_START",
            self._scenario.identifiant,
            "OK:debut_simulation",
        )

    def lire_profil(self) -> dict[str, Any]:
        """Simule la lecture du profil navigateur fictif, sans jamais y acceder.

        Les categories attendues sont toujours examinees dans l'ordre :
        identifiants, cookies, historique. Une categorie absente ou vide
        produit 0 entree et ne fait jamais echouer la lecture.
        """

        categories_examinees = list(CATEGORIES)
        for categorie in self._scenario.profil:
            if categorie not in categories_examinees:
                categories_examinees.append(categorie)

        details: list[dict[str, Any]] = []
        total = 0
        for categorie in categories_examinees:
            presente = categorie in self._scenario.profil
            entrees = self._scenario.profil.get(categorie, ())
            nombre = len(entrees)
            total += nombre
            if not presente:
                statut, resultat = "ABSENTE", "ABSENTE:0_entree"
            elif nombre == 0:
                statut, resultat = "VIDE", "VIDE:0_entree"
            else:
                statut, resultat = "OK", f"OK:{_libelle_entrees(nombre)}"
            self._journaliser("LIRE_PROFIL", categorie, resultat)
            details.append(
                {
                    "nom": categorie,
                    "presente": presente,
                    "nombre": nombre,
                    "statut": statut,
                    "resultat": resultat,
                }
            )

        total_resultat = f"OK:{_libelle_entrees(total)}"
        self._journaliser("LIRE_PROFIL", "TOTAL", total_resultat)
        return {
            "categories": details,
            "total": total,
            "total_resultat": total_resultat,
        }

    def bloquer(self, identifiant: str) -> str:
        """Tente de bloquer un fichier FICTIF.

        Retourne :
        - 'OK' si l'etat a reellement change (disponible -> bloque) ;
        - 'DEJA_BLOQUE' si le fichier etait deja bloque (aucun changement) ;
        - 'ECHEC' si l'identifiant est inconnu.
        """

        if identifiant not in self._etats:
            self._journaliser("BLOQUER", identifiant, "ECHEC:identifiant_inconnu")
            return "ECHEC"
        if self._etats[identifiant] == ETAT_BLOQUE:
            self._journaliser("BLOQUER", identifiant, "DEJA_BLOQUE:aucun_changement")
            return "DEJA_BLOQUE"
        self._etats[identifiant] = ETAT_BLOQUE
        self._journaliser("BLOQUER", identifiant, "OK:disponible->bloque")
        return "OK"

    def restaurer(self, identifiant: str) -> str:
        """Tente de restaurer un fichier FICTIF (bloque -> disponible)."""

        if identifiant not in self._etats:
            self._journaliser("RESTAURER", identifiant, "ECHEC:identifiant_inconnu")
            return "ECHEC"
        if self._etats[identifiant] == ETAT_DISPONIBLE:
            self._journaliser("RESTAURER", identifiant, "DEJA_DISPONIBLE:aucun_changement")
            return "DEJA_DISPONIBLE"
        self._etats[identifiant] = ETAT_DISPONIBLE
        self._journaliser("RESTAURER", identifiant, "OK:bloque->disponible")
        return "OK"

    def restaurer_tout(self) -> list[str]:
        """Restaure tous les fichiers fictifs du registre."""

        return [self.restaurer(fichier.identifiant) for fichier in self._scenario.fichiers]

    def compteurs(self) -> dict[str, int]:
        """Compteurs courants.

        'bloques' et 'disponibles' comptent des FICHIERS DISTINCTS, jamais le
        nombre de tentatives. 'tentatives_blocage' et 'changements_reels'
        permettent justement de comparer les deux.
        """

        disponibles = sum(1 for etat in self._etats.values() if etat == ETAT_DISPONIBLE)
        bloques = sum(1 for etat in self._etats.values() if etat == ETAT_BLOQUE)
        tentatives = sum(1 for evenement in self._journal if evenement["action"] == "BLOQUER")
        changements = sum(
            1
            for evenement in self._journal
            if evenement["action"] == "BLOQUER" and evenement["resultat"].startswith("OK:")
        )
        restaurations = sum(
            1
            for evenement in self._journal
            if evenement["action"] == "RESTAURER" and evenement["resultat"].startswith("OK:")
        )
        return {
            "total_fichiers": len(self._etats),
            "disponibles": disponibles,
            "bloques": bloques,
            "tentatives_blocage": tentatives,
            "changements_reels": changements,
            "restaurations_reelles": restaurations,
        }

    # ------------------------------------------------------------- preuves

    def enregistrer_etat_initial(self) -> None:
        for identifiant, etat in self._etats.items():
            self._journaliser("ETAT_INITIAL", identifiant, etat)

    def enregistrer_etat_final(self) -> None:
        for identifiant, etat in self._etats.items():
            self._journaliser("ETAT_FINAL", identifiant, etat)

    def enregistrer_compteurs(self, phase: str) -> dict[str, int]:
        """Journalise les compteurs pour une phase donnee ('AVANT', etc.)."""

        compteurs = self.compteurs()
        self._journaliser(
            "COMPTEURS",
            phase,
            f"disponibles={compteurs['disponibles']};bloques={compteurs['bloques']}",
        )
        if phase == "AVANT":
            self._compteurs_avant = dict(compteurs)
        elif phase == "APRES_BLOCAGES":
            self._compteurs_apres_blocages = dict(compteurs)
        elif phase == "APRES_RESTAURATION":
            self._compteurs_finaux = dict(compteurs)
        return compteurs

    def enregistrer_bilan_blocages(self) -> dict[str, int]:
        compteurs = self.compteurs()
        self._journaliser(
            "BILAN",
            "BLOCAGES",
            "tentatives={tentatives_blocage};changements_reels={changements_reels};"
            "fichiers_bloques={bloques}".format(**compteurs),
        )
        return compteurs

    def enregistrer_bilan_restauration(self) -> dict[str, int]:
        compteurs = self.compteurs()
        self._journaliser(
            "BILAN",
            "RESTAURATION",
            "restaurations_reelles={restaurations_reelles};disponibles={disponibles};"
            "bloques={bloques}".format(**compteurs),
        )
        return compteurs

    def verifier_restauration(self) -> bool:
        """Compare l'etat courant a l'etat initial et journalise la preuve."""

        ok = self._etats == self._etat_initial
        self._verification_ok = ok
        self._journaliser(
            "VERIFICATION",
            "TOUS",
            "OK:etat_initial_retabli" if ok else "ECHEC:etat_initial_non_retabli",
        )
        return ok

    def terminer(self) -> bool:
        """Cloture la simulation avec un verdict global."""

        ok = (
            self._verification_ok is True
            and self._etats == self._etat_initial
            and all(etat == ETAT_DISPONIBLE for etat in self._etats.values())
        )
        self._verdict = (
            "OK : état initial entièrement rétabli"
            if ok
            else "ÉCHEC : état initial non rétabli"
        )
        self._journaliser(
            "SIMULATION_END",
            self._scenario.identifiant,
            "OK:incident_simule_et_restaure" if ok else "ECHEC:etat_non_retabli",
        )
        self._termine = True
        return ok

    # ------------------------------------------------------ plan complet

    def plan_simulation(self) -> list[tuple[str, Callable[[], Any]]]:
        """Construit le plan ordonne d'une simulation complete.

        Retourne une liste de (libelle lisible, action sans argument). C'est ce
        plan unique qui est execute par l'interface, la ligne de commande et
        les tests, afin que le deroulement soit toujours identique.
        """

        scenario = self._scenario
        plan: list[tuple[str, Callable[[], Any]]] = []
        plan.append(("Initialiser la simulation", self.demarrer))
        plan.append(("Photographier l'état initial", self.enregistrer_etat_initial))
        plan.append(
            ("Relever les compteurs avant incident", lambda: self.enregistrer_compteurs("AVANT"))
        )
        plan.append(("Lire le profil fictif", self.lire_profil))

        for fichier in scenario.fichiers:
            for tentative in range(1, scenario.tentatives_par_fichier + 1):
                plan.append(
                    (
                        f"Tenter de bloquer {fichier.identifiant} "
                        f"(tentative {tentative}/{scenario.tentatives_par_fichier})",
                        lambda fid=fichier.identifiant: self.bloquer(fid),
                    )
                )

        plan.append(
            (
                "Relever les compteurs après blocages",
                lambda: self.enregistrer_compteurs("APRES_BLOCAGES"),
            )
        )
        plan.append(("Dresser le bilan des blocages", self.enregistrer_bilan_blocages))

        for fichier in scenario.fichiers:
            plan.append(
                (
                    f"Restaurer {fichier.identifiant}",
                    lambda fid=fichier.identifiant: self.restaurer(fid),
                )
            )

        plan.append(("Photographier l'état final", self.enregistrer_etat_final))
        plan.append(
            (
                "Relever les compteurs après restauration",
                lambda: self.enregistrer_compteurs("APRES_RESTAURATION"),
            )
        )
        plan.append(("Dresser le bilan de la restauration", self.enregistrer_bilan_restauration))
        plan.append(("Vérifier le retour à l'état initial", self.verifier_restauration))
        plan.append(("Clôturer la simulation", self.terminer))
        return plan

    def executer_simulation(self) -> "SilentIncidentSimulator":
        """Execute la simulation complete et retourne le simulateur."""

        if self._journal:
            raise RuntimeError(
                "Le simulateur contient déjà un journal : appelez reinitialiser() avant de relancer."
            )
        for _, action in self.plan_simulation():
            action()
        return self

    # ------------------------------------------------------------ export

    def _etat_compteurs_initial(self) -> dict[str, int]:
        return dict(self._compteurs_initiaux)

    def exporter_journal(
        self,
        dossier: str | Path,
        nom_base: str | None = None,
    ) -> tuple[Path, Path]:
        """Exporte le journal horodate en TXT lisible et en JSON structure.

        Retourne (chemin_txt, chemin_json). Le scenario et les compteurs sont
        inclus ; le journal exporte contient l'empreinte SHA-256 de chaque
        evenement ainsi que la verification de la chaine complete.
        """

        dossier = Path(dossier)
        dossier.mkdir(parents=True, exist_ok=True)
        horodatage = datetime.now().strftime("%Y%m%d_%H%M%S")
        brut = nom_base or f"journal_{self._scenario.identifiant}_{horodatage}"
        # Assainit le nom de base : aucun separateur de dossier ni caractere special,
        # pour qu'un identifiant de scenario importe ne puisse pas ecrire hors du dossier.
        base = re.sub(r"[^A-Za-z0-9._-]+", "_", brut).strip("._")[:90] or "journal"
        chemin_json = dossier / f"{base}.json"
        chemin_txt = dossier / f"{base}.txt"
        compteur = 2
        while chemin_txt.exists() or chemin_json.exists():
            chemin_json = dossier / f"{base}_{compteur}.json"
            chemin_txt = dossier / f"{base}_{compteur}.txt"
            compteur += 1

        evenements = self.journal
        chaine_valide = verifier_chaine_journal(evenements)
        compteurs_finaux = (
            dict(self._compteurs_finaux) if self._compteurs_finaux else self.compteurs()
        )
        compteurs_avant = (
            dict(self._compteurs_avant)
            if self._compteurs_avant
            else self._etat_compteurs_initial()
        )
        verdict = self._verdict or "Simulation en cours ou non exécutée"

        charge = {
            "projet": "P4 Silent Execution — simulation fictive de rançongiciel",
            "avertissement": (
                "Données entièrement fictives et conservées en mémoire. "
                "Aucun fichier réel n'a été lu, chiffré ou modifié."
            ),
            "scenario": {
                "id": self._scenario.identifiant,
                "titre": self._scenario.titre,
                "description": self._scenario.description,
                "source": self._scenario.source,
            },
            "exporte_le": datetime.now().isoformat(timespec="seconds"),
            "integrite": {
                "algorithme": ALGORITHME_INTEGRITE,
                "empreinte_finale": self.empreinte_finale,
                "chaine_verifiee": chaine_valide,
                "nb_evenements": len(evenements),
            },
            "compteurs_initiaux": self._etat_compteurs_initial(),
            "compteurs_avant": compteurs_avant,
            "compteurs_apres_blocages": self._compteurs_apres_blocages,
            "compteurs_finaux": compteurs_finaux,
            "verdict": verdict,
            "evenements": evenements,
        }
        chemin_json.write_text(
            json.dumps(charge, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        lignes: list[str] = []
        separateur = "=" * 78
        lignes.append(separateur)
        lignes.append(" P4 Silent Execution — Journal d'audit (simulation 100 % fictive)")
        lignes.append(separateur)
        lignes.append(f"Scénario    : {self._scenario.titre} ({self._scenario.identifiant})")
        if self._scenario.description:
            lignes.append(f"Description : {self._scenario.description}")
        lignes.append(f"Exporté le  : {datetime.now().isoformat(timespec='seconds')}")
        lignes.append(
            "Avertissement : données entièrement fictives, en mémoire. "
            "Aucun fichier réel n'a été touché."
        )
        lignes.append("-" * 78)
        lignes.append("Déroulement horodaté")
        lignes.append("-" * 78)
        for evenement in evenements:
            lignes.append(
                f"[{evenement['seq']:03d}] [{evenement['heure']}] "
                f"{evenement['action']:<15} {evenement['id']:<24} -> {evenement['resultat']}"
            )
        if not evenements:
            lignes.append("(journal vide)")
        lignes.append("-" * 78)
        lignes.append("Bilan")
        lignes.append("-" * 78)
        lignes.append(
            "Compteurs avant     : disponibles={disponibles};bloques={bloques}".format(
                **compteurs_avant
            )
        )
        if self._compteurs_apres_blocages:
            lignes.append(
                "Après blocages      : disponibles={disponibles};bloques={bloques}".format(
                    **self._compteurs_apres_blocages
                )
            )
        lignes.append(
            "Compteurs finaux    : disponibles={disponibles};bloques={bloques}".format(
                **compteurs_finaux
            )
        )
        lignes.append(
            f"Tentatives / réussies : {compteurs_finaux['tentatives_blocage']} / "
            f"{compteurs_finaux['changements_reels']} (fichiers distincts bloqués)"
        )
        lignes.append(f"Verdict             : {verdict}")
        lignes.append(
            f"Intégrité {ALGORITHME_INTEGRITE}  : "
            f"{'OK (chaîne valide)' if chaine_valide else 'ÉCHEC (chaîne rompue)'} — "
            f"{len(evenements)} événement(s)"
        )
        lignes.append(f"Empreinte finale    : {self.empreinte_finale}")
        lignes.append(separateur)
        chemin_txt.write_text("\n".join(lignes) + "\n", encoding="utf-8")

        return chemin_txt, chemin_json
