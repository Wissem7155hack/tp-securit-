"""Interface graphique du mini-projet P4 - Silent Execution.

Une calculatrice Python fonctionnelle sert de point d'entree ; le bouton
"Lancer la simulation" rejoue un incident fictif en memoire (profil navigateur
invente, registre de fichiers fictifs, journal horodate). Aucun fichier reel
et aucun profil navigateur reel ne sont lus ou modifies.
"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Any

from calculatrice import Calculatrice
from simulator import (
    CATEGORIES,
    ETAT_BLOQUE,
    ETAT_DISPONIBLE,
    FichierFictif,
    Scenario,
    ScenarioError,
    SilentIncidentSimulator,
    charger_scenario,
    charger_scenarios,
    verifier_chaine_journal,
)

RACINE = Path(__file__).resolve().parent
DOSSIER_SCENARIOS = RACINE / "scenarios"
DOSSIER_LOGS = RACINE / "logs"

# Palette sombre (contrastes eleves pour la video et la projection).
BG = "#0b1220"
PANNEAU = "#111c2e"
PANNEAU_2 = "#17243a"
CARTE = "#162238"
BORDURE = "#26364f"
TEXTE = "#e2e8f0"
TEXTE_DISCRET = "#94a3b8"
TEXTE_FAIBLE = "#7c91ac"
ACCENT = "#38bdf8"
VERT_CLAIR = "#86efac"
VERT_FOND = "#123a2a"
ROUGE_CLAIR = "#fca5a5"
ROUGE_FOND = "#4a1515"
BLEU = "#2563eb"


def _pluriel(nombre: int, singulier: str, pluriel: str | None = None) -> str:
    if nombre > 1:
        return f"{nombre} {pluriel or singulier + 's'}"
    return f"{nombre} {singulier}"


class Application:
    """Fenetre principale : calculatrice + tableau de bord de simulation."""

    DELAI_ETAPE_MS = 260

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self._initialiser_etat()
        self._configurer_fenetre()
        self._configurer_styles()
        self._construire_interface()
        self._charger_scenarios_initiaux()
        self._lier_evenements()

        if self._scenarios:
            self.combo_scenario.current(0)
            self._scenario_selectionne()
        else:
            self._afficher_aucun_scenario()

    # ------------------------------------------------------------ etat

    def _initialiser_etat(self) -> None:
        self._scenarios: list[Scenario] = []
        self._par_id: dict[str, Scenario] = {}
        self._libelles: dict[str, Scenario] = {}
        self._erreurs_scenarios: list[str] = []
        self.simulateur: SilentIncidentSimulator | None = None
        self._plan: list[tuple[str, Any]] = []
        self._index_plan = 0
        self._journal_affiche = 0
        self._en_cours = False
        self._after_id: str | None = None
        self._cartes: dict[str, dict[str, tk.Widget]] = {}
        self._contenus_fictifs: dict[str, str] = {}
        self.calculatrice = Calculatrice()

    # ------------------------------------------------------ fenetre/styles

    def _configurer_fenetre(self) -> None:
        self.root.title("Silent Execution · P4 — Simulateur d'incident fictif")
        self.root.configure(bg=BG)
        largeur_ecran = self.root.winfo_screenwidth()
        hauteur_ecran = self.root.winfo_screenheight()
        largeur = min(1320, max(1080, largeur_ecran - 40))
        hauteur = min(880, max(640, hauteur_ecran - 50))
        x = max(0, (largeur_ecran - largeur) // 2)
        y = max(0, (hauteur_ecran - hauteur) // 2 - 10)
        self.root.geometry(f"{largeur}x{hauteur}+{x}+{y}")
        self.root.minsize(1080, 640)
        self._compact = hauteur < 800

        familles = set(tkfont.families(self.root))
        self.police = "Segoe UI" if "Segoe UI" in familles else "Arial"
        self.police_mono = "Consolas" if "Consolas" in familles else "Courier New"

    def _configurer_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        self.root.option_add("*TCombobox*Listbox.background", "#0a1322")
        self.root.option_add("*TCombobox*Listbox.foreground", TEXTE)
        self.root.option_add("*TCombobox*Listbox.selectBackground", BLEU)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

        style.configure(
            "Sombre.TCombobox",
            fieldbackground="#0a1322",
            background="#1b2a41",
            foreground=TEXTE,
            arrowcolor=TEXTE_DISCRET,
            bordercolor=BORDURE,
            lightcolor=BORDURE,
            darkcolor=BORDURE,
            padding=5,
            relief="flat",
        )
        style.map(
            "Sombre.TCombobox",
            fieldbackground=[("readonly", "#0a1322"), ("disabled", PANNEAU)],
            foreground=[("readonly", TEXTE), ("disabled", TEXTE_FAIBLE)],
            selectbackground=[("readonly", "#0a1322")],
            selectforeground=[("readonly", TEXTE)],
            background=[("active", "#243650")],
            arrowcolor=[("disabled", "#475569")],
        )

        style.configure(
            "Sombre.Vertical.TScrollbar",
            background="#243650",
            troughcolor=PANNEAU,
            bordercolor=PANNEAU,
            arrowcolor=TEXTE_DISCRET,
            relief="flat",
            width=9,
        )
        style.map("Sombre.Vertical.TScrollbar", background=[("active", "#334a6b")])

        style.configure(
            "Journal.Treeview",
            background="#081120",
            fieldbackground="#081120",
            foreground="#cbd5e1",
            rowheight=25,
            borderwidth=0,
            relief="flat",
            font=(self.police_mono, 9),
        )
        style.configure(
            "Journal.Treeview.Heading",
            background="#182840",
            foreground="#9fb3cc",
            relief="flat",
            borderwidth=0,
            font=(self.police, 8, "bold"),
            padding=(6, 5),
        )
        style.map("Journal.Treeview.Heading", background=[("active", "#223752")])
        style.map(
            "Journal.Treeview",
            background=[("selected", "#1d4ed8")],
            foreground=[("selected", "#ffffff")],
        )

    # ---------------------------------------------------------- interface

    def _creer_carte(self, parent: tk.Widget) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=PANNEAU,
            highlightbackground=BORDURE,
            highlightthickness=1,
        )

    def _construire_interface(self) -> None:
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        self._construire_entete()

        corps = tk.Frame(self.root, bg=BG)
        corps.grid(row=1, column=0, sticky="nsew", padx=18, pady=(2, 14))
        corps.grid_columnconfigure(0, weight=0, minsize=348)
        corps.grid_columnconfigure(1, weight=1)
        corps.grid_rowconfigure(0, weight=1)

        self.colonne_gauche = tk.Frame(corps, bg=BG)
        self.colonne_gauche.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.colonne_gauche.grid_columnconfigure(0, weight=1)
        self.colonne_gauche.grid_rowconfigure(2, weight=1)

        self.colonne_droite = tk.Frame(corps, bg=BG)
        self.colonne_droite.grid(row=0, column=1, sticky="nsew")
        self.colonne_droite.grid_columnconfigure(0, weight=1)
        self.colonne_droite.grid_rowconfigure(3, weight=1)

        self._construire_calculatrice(self.colonne_gauche)
        self._construire_scenarios(self.colonne_gauche)
        self._construire_pied_gauche(self.colonne_gauche)
        self._construire_tuiles(self.colonne_droite)
        self._construire_fichiers(self.colonne_droite)
        self._construire_banniere(self.colonne_droite)
        self._construire_journal(self.colonne_droite)

    def _construire_entete(self) -> None:
        entete = tk.Frame(self.root, bg=BG)
        entete.grid(row=0, column=0, sticky="ew", padx=20, pady=(12, 6))
        entete.grid_columnconfigure(1, weight=1)

        gauche = tk.Frame(entete, bg=BG)
        gauche.grid(row=0, column=0, sticky="w")
        tk.Label(
            gauche,
            text="Silent Execution",
            font=(self.police, 20, "bold"),
            bg=BG,
            fg="#f8fafc",
        ).pack(anchor="w")
        tk.Label(
            gauche,
            text="Simulateur pédagogique de rançongiciel · données 100 % fictives, en mémoire",
            font=(self.police, 9),
            bg=BG,
            fg="#8ca1bd",
        ).pack(anchor="w")

        droite = tk.Frame(entete, bg=BG)
        droite.grid(row=0, column=2, sticky="e")
        tk.Label(
            droite,
            text="P4 · Sécurité Informatique",
            font=(self.police, 8, "bold"),
            bg=PANNEAU_2,
            fg="#bfdbfe",
            padx=10,
            pady=5,
        ).pack(side="left", padx=(0, 6))
        tk.Label(
            droite,
            text="Aucun fichier réel touché",
            font=(self.police, 8, "bold"),
            bg=VERT_FOND,
            fg=VERT_CLAIR,
            padx=10,
            pady=5,
        ).pack(side="left")

    def _bouton(
        self,
        parent: tk.Widget,
        texte: str,
        commande: Any,
        fond: str,
        fond_actif: str,
        couleur: str,
        police: tuple[Any, ...],
        **options: Any,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=texte,
            command=commande,
            bg=fond,
            activebackground=fond_actif,
            fg=couleur,
            activeforeground=couleur,
            font=police,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            **options,
        )

    def _construire_calculatrice(self, parent: tk.Widget) -> None:
        compact = self._compact
        carte = self._creer_carte(parent)
        carte.grid(row=0, column=0, sticky="ew", pady=(0, 6 if compact else 10))

        entete = tk.Frame(carte, bg=PANNEAU)
        entete.pack(fill="x", padx=14, pady=(6, 4) if compact else (9, 6))
        tk.Label(
            entete,
            text="Calculatrice",
            font=(self.police, 10, "bold"),
            bg=PANNEAU,
            fg=TEXTE,
        ).pack(side="left")

        ecran = tk.Frame(
            carte,
            bg="#08101e",
            highlightbackground="#1c2c45",
            highlightthickness=1,
        )
        ecran.pack(fill="x", padx=12)
        self.var_affichage = tk.StringVar(value="0")
        tk.Label(
            ecran,
            textvariable=self.var_affichage,
            bg="#08101e",
            fg="#f8fafc",
            font=(self.police_mono, 20 if compact else 24, "bold"),
            anchor="e",
            padx=14,
            height=1,
        ).pack(fill="x", pady=(7, 7) if compact else (10, 10))

        clavier = tk.Frame(carte, bg=PANNEAU)
        clavier.pack(fill="x", padx=9, pady=(5, 7) if compact else (8, 11))

        # Calculatrice simple : exactement 16 touches (chiffres, + - * /, C, =).
        touches = [
            [("7", "7", "chiffre"), ("8", "8", "chiffre"), ("9", "9", "chiffre"), ("÷", "/", "op")],
            [("4", "4", "chiffre"), ("5", "5", "chiffre"), ("6", "6", "chiffre"), ("×", "*", "op")],
            [("1", "1", "chiffre"), ("2", "2", "chiffre"), ("3", "3", "chiffre"), ("−", "-", "op")],
            [("0", "0", "chiffre"), ("C", "C", "danger"), ("=", "=", "egal"), ("+", "+", "op")],
        ]
        self.touches_calculatrice = [texte for rangee in touches for texte, _, _ in rangee]
        styles_boutons = {
            "chiffre": ("#15243a", "#1e3350", "#f1f5f9"),
            "op": ("#1d3a5f", "#274c7a", "#bfdbfe"),
            "danger": ("#3b1b25", "#552332", "#fda4af"),
            "egal": ("#1d4ed8", "#2563eb", "#ffffff"),
        }

        for colonne in range(4):
            clavier.grid_columnconfigure(colonne, weight=1, uniform="calc")
        for ligne, rangee in enumerate(touches):
            for colonne, (texte, touche, genre) in enumerate(rangee):
                fond, fond_actif, couleur = styles_boutons[genre]
                bouton = self._bouton(
                    clavier,
                    texte,
                    lambda t=touche: self._appuyer_calculatrice(t),
                    fond,
                    fond_actif,
                    couleur,
                    (self.police, 11 if compact else 13, "bold"),
                    takefocus=False,
                )
                bouton.grid(
                    row=ligne,
                    column=colonne,
                    sticky="nsew",
                    padx=2,
                    pady=1 if compact else 2,
                    ipady=3 if compact else 6,
                )

    def _construire_scenarios(self, parent: tk.Widget) -> None:
        compact = self._compact
        self.carte_scenarios = self._creer_carte(parent)
        self.carte_scenarios.grid(row=1, column=0, sticky="nsew")

        entete = tk.Frame(self.carte_scenarios, bg=PANNEAU)
        entete.pack(fill="x", padx=14, pady=(6, 4) if compact else (9, 6))
        tk.Label(
            entete,
            text="Scénario fictif",
            font=(self.police, 10, "bold"),
            bg=PANNEAU,
            fg=TEXTE,
        ).pack(side="left")
        self.bouton_importer = self._bouton(
            entete,
            "Importer un JSON…",
            self._importer_scenario,
            PANNEAU_2,
            "#243650",
            "#bfdbfe",
            (self.police, 7, "bold"),
            padx=8,
            pady=3,
            takefocus=False,
        )
        self.bouton_importer.pack(side="right")

        self.combo_scenario = ttk.Combobox(
            self.carte_scenarios,
            state="readonly",
            style="Sombre.TCombobox",
            font=(self.police, 9),
        )
        self.combo_scenario.pack(fill="x", padx=14, pady=(0, 5) if compact else (0, 8))

        cadre_prediction = tk.Frame(
            self.carte_scenarios,
            bg="#0a1322",
            highlightbackground="#1c2c45",
            highlightthickness=1,
        )
        cadre_prediction.pack(fill="x", padx=14, pady=(0, 5) if compact else (0, 8))
        tk.Label(
            cadre_prediction,
            text="PRÉDICTION AVANT LANCEMENT",
            font=(self.police, 7, "bold"),
            bg="#0a1322",
            fg=ACCENT,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(4, 1) if compact else (7, 2))
        self.var_prediction = tk.StringVar(value="")
        self.label_prediction = tk.Label(
            cadre_prediction,
            textvariable=self.var_prediction,
            font=(self.police, 7 if compact else 8),
            bg="#0a1322",
            fg="#d5e0ee",
            justify="left",
            anchor="w",
            wraplength=310,
        )
        self.label_prediction.pack(fill="x", padx=10)
        self.var_preuve = tk.StringVar(value="")
        self.label_preuve = tk.Label(
            cadre_prediction,
            textvariable=self.var_preuve,
            font=(self.police, 7),
            bg="#0a1322",
            fg=TEXTE_FAIBLE,
            justify="left",
            anchor="w",
            wraplength=310,
        )
        self.label_preuve.pack(fill="x", padx=10, pady=(2, 4) if compact else (4, 7))
        cadre_prediction.bind(
            "<Configure>",
            lambda evenement: (
                self.label_prediction.configure(wraplength=max(180, evenement.width - 22)),
                self.label_preuve.configure(wraplength=max(180, evenement.width - 22)),
            ),
        )

        actions = tk.Frame(self.carte_scenarios, bg=PANNEAU)
        actions.pack(fill="x", padx=14, pady=(0, 5) if compact else (0, 7))
        actions.grid_columnconfigure(0, weight=3)
        actions.grid_columnconfigure(1, weight=1)
        self.bouton_lancer = self._bouton(
            actions,
            "▶  Lancer la simulation",
            self.lancer_simulation,
            "#b91c1c",
            "#dc2626",
            "#ffffff",
            (self.police, 9 if compact else 10, "bold"),
            pady=6 if compact else 8,
            takefocus=False,
        )
        self.bouton_lancer.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.bouton_reinitialiser = self._bouton(
            actions,
            "Réinitialiser",
            self.reinitialiser_simulation,
            PANNEAU_2,
            "#243650",
            TEXTE,
            (self.police, 8, "bold"),
            pady=6 if compact else 8,
            takefocus=False,
        )
        self.bouton_reinitialiser.grid(row=0, column=1, sticky="ew")

        self.var_statut = tk.StringVar(value="Prêt.")
        self.label_statut = tk.Label(
            self.carte_scenarios,
            textvariable=self.var_statut,
            font=(self.police, 8),
            bg=PANNEAU,
            fg="#9fb3cc",
            anchor="w",
            justify="left",
            wraplength=315,
        )
        self.label_statut.pack(fill="x", padx=14, pady=(0, 5) if compact else (0, 8))
        self.carte_scenarios.bind(
            "<Configure>",
            lambda evenement: self.label_statut.configure(
                wraplength=max(180, evenement.width - 30)
            ),
        )

    def _construire_pied_gauche(self, parent: tk.Widget) -> None:
        pied = tk.Frame(parent, bg=BG)
        pied.grid(row=2, column=0, sticky="sew", pady=(6, 0))
        tk.Label(
            pied,
            text="Tout reste fictif et en mémoire · aucun accès aux vrais fichiers",
            font=(self.police, 7),
            bg=BG,
            fg="#5f7691",
            anchor="w",
            justify="left",
            wraplength=330,
        ).pack(anchor="w")

    def _construire_tuiles(self, parent: tk.Widget) -> None:
        cadre = tk.Frame(parent, bg=BG)
        cadre.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        for colonne in range(4):
            cadre.grid_columnconfigure(colonne, weight=1, uniform="tuiles")

        self._tuiles: dict[str, dict[str, tk.Label]] = {}
        titres = [
            ("profil", "Profil fictif"),
            ("disponibles", "Fichiers disponibles"),
            ("bloques", "Fichiers bloqués"),
            ("tentatives", "Tentatives / effets"),
        ]
        for colonne, (cle, titre) in enumerate(titres):
            tuile = tk.Frame(
                cadre,
                bg=PANNEAU,
                highlightbackground=BORDURE,
                highlightthickness=1,
            )
            tuile.grid(
                row=0,
                column=colonne,
                sticky="nsew",
                padx=(0 if colonne == 0 else 4, 0 if colonne == 3 else 4),
            )
            tk.Label(
                tuile,
                text=titre.upper(),
                font=(self.police, 7, "bold"),
                bg=PANNEAU,
                fg=TEXTE_FAIBLE,
                anchor="w",
            ).pack(fill="x", padx=10, pady=(7, 0))
            valeur = tk.Label(
                tuile,
                text="—",
                font=(self.police, 16, "bold"),
                bg=PANNEAU,
                fg=TEXTE,
                anchor="w",
            )
            valeur.pack(fill="x", padx=10)
            sous = tk.Label(
                tuile,
                text="",
                font=(self.police, 7),
                bg=PANNEAU,
                fg="#8296b0",
                anchor="w",
            )
            sous.pack(fill="x", padx=10, pady=(0, 6))
            self._tuiles[cle] = {"valeur": valeur, "sous": sous}

    def _construire_fichiers(self, parent: tk.Widget) -> None:
        carte = self._creer_carte(parent)
        carte.grid(row=1, column=0, sticky="ew", pady=(0, 8))

        entete = tk.Frame(carte, bg=PANNEAU)
        entete.pack(fill="x", padx=14, pady=(8, 2))
        tk.Label(
            entete,
            text="Registre des fichiers fictifs",
            font=(self.police, 10, "bold"),
            bg=PANNEAU,
            fg=TEXTE,
        ).pack(side="left")
        tk.Label(
            entete,
            text="en mémoire uniquement",
            font=(self.police, 7),
            bg=PANNEAU,
            fg=TEXTE_FAIBLE,
        ).pack(side="right")

        corps = tk.Frame(carte, bg=PANNEAU)
        corps.pack(fill="x", padx=8, pady=(0, 5))
        corps.grid_columnconfigure(0, weight=1)
        corps.grid_rowconfigure(0, weight=1)

        self._canvas_fichiers = tk.Canvas(
            corps,
            bg=PANNEAU,
            highlightthickness=0,
            height=106,
        )
        self._canvas_fichiers.grid(row=0, column=0, sticky="ew")
        barre = ttk.Scrollbar(
            corps,
            orient="vertical",
            command=self._canvas_fichiers.yview,
            style="Sombre.Vertical.TScrollbar",
        )
        barre.grid(row=0, column=1, sticky="ns")
        self._canvas_fichiers.configure(yscrollcommand=barre.set)

        self._inner_fichiers = tk.Frame(self._canvas_fichiers, bg=PANNEAU)
        self._fenetre_fichiers = self._canvas_fichiers.create_window(
            (0, 0), window=self._inner_fichiers, anchor="nw"
        )
        self._inner_fichiers.bind(
            "<Configure>",
            lambda _: self._canvas_fichiers.configure(
                scrollregion=self._canvas_fichiers.bbox("all")
            ),
        )
        self._canvas_fichiers.bind(
            "<Configure>",
            lambda evenement: self._canvas_fichiers.itemconfigure(
                self._fenetre_fichiers, width=evenement.width
            ),
        )

    def _construire_banniere(self, parent: tk.Widget) -> None:
        self.var_verdict = tk.StringVar(
            value="Prêt · la prédiction est affichée à gauche ; lancez la simulation pour produire les preuves."
        )
        self.banniere_verdict = tk.Label(
            parent,
            textvariable=self.var_verdict,
            bg=PANNEAU_2,
            fg="#9fb3cc",
            font=(self.police, 8, "bold"),
            anchor="w",
            justify="left",
            padx=12,
            pady=7,
            wraplength=800,
        )
        self.banniere_verdict.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        parent.bind(
            "<Configure>",
            lambda evenement: self.banniere_verdict.configure(
                wraplength=max(250, evenement.width - 28)
            ),
        )

    def _construire_journal(self, parent: tk.Widget) -> None:
        carte = self._creer_carte(parent)
        carte.grid(row=3, column=0, sticky="nsew")
        carte.grid_columnconfigure(0, weight=1)
        carte.grid_rowconfigure(1, weight=1)

        entete = tk.Frame(carte, bg=PANNEAU)
        entete.grid(row=0, column=0, sticky="ew", padx=14, pady=(8, 5))
        entete.grid_columnconfigure(1, weight=1)
        tk.Label(
            entete,
            text="Journal horodaté",
            font=(self.police, 10, "bold"),
            bg=PANNEAU,
            fg=TEXTE,
        ).grid(row=0, column=0, sticky="w")
        self.var_integrite = tk.StringVar(value="Intégrité : en attente")
        self.label_integrite = tk.Label(
            entete,
            textvariable=self.var_integrite,
            font=(self.police, 7, "bold"),
            bg=PANNEAU,
            fg=TEXTE_FAIBLE,
            anchor="e",
        )
        self.label_integrite.grid(row=0, column=1, sticky="e")

        cadre_tableau = tk.Frame(carte, bg="#081120")
        cadre_tableau.grid(row=1, column=0, sticky="nsew", padx=9, pady=(0, 4))
        cadre_tableau.grid_columnconfigure(0, weight=1)
        cadre_tableau.grid_rowconfigure(0, weight=1)

        colonnes = ("seq", "heure", "action", "id", "resultat")
        self.tableau_journal = ttk.Treeview(
            cadre_tableau,
            columns=colonnes,
            show="headings",
            style="Journal.Treeview",
            selectmode="browse",
            height=8,
        )
        self.tableau_journal.grid(row=0, column=0, sticky="nsew")
        barre = ttk.Scrollbar(
            cadre_tableau,
            orient="vertical",
            command=self.tableau_journal.yview,
            style="Sombre.Vertical.TScrollbar",
        )
        barre.grid(row=0, column=1, sticky="ns")
        self.tableau_journal.configure(yscrollcommand=barre.set)

        entetes = {
            "seq": ("#", 42, 38, False, "center"),
            "heure": ("Heure", 96, 88, False, "w"),
            "action": ("Action", 142, 110, False, "w"),
            "id": ("Identifiant fictif", 190, 120, False, "w"),
            "resultat": ("Résultat", 330, 180, True, "w"),
        }
        for cle, (texte, largeur, minimum, etirer, ancrage) in entetes.items():
            self.tableau_journal.heading(cle, text=texte)
            self.tableau_journal.column(
                cle,
                width=largeur,
                minwidth=minimum,
                stretch=etirer,
                anchor=ancrage,
            )
        for nom, couleur in (
            ("ok", VERT_CLAIR),
            ("deja", "#fcd34d"),
            ("echec", ROUGE_CLAIR),
            ("info", "#cbd5e1"),
        ):
            self.tableau_journal.tag_configure(nom, foreground=couleur)

        pied = tk.Frame(carte, bg=PANNEAU)
        pied.grid(row=2, column=0, sticky="ew", padx=14, pady=(2, 8))
        pied.grid_columnconfigure(0, weight=1)
        self.var_export = tk.StringVar(value="Aucun export pour l'instant.")
        self.label_export = tk.Label(
            pied,
            textvariable=self.var_export,
            font=(self.police, 7),
            bg=PANNEAU,
            fg=TEXTE_FAIBLE,
            anchor="w",
            justify="left",
        )
        self.label_export.grid(row=0, column=0, sticky="w")
        self.bouton_exporter = self._bouton(
            pied,
            "Exporter le journal (TXT + JSON)",
            self.exporter_journal,
            "#0f766e",
            "#0d9488",
            "#ffffff",
            (self.police, 8, "bold"),
            padx=10,
            pady=5,
            takefocus=False,
        )
        self.bouton_exporter.grid(row=0, column=1, sticky="e", padx=(10, 0))

    # ---------------------------------------------------- scenarios/donnees

    def _charger_scenarios_initiaux(self) -> None:
        scenarios, erreurs = charger_scenarios(DOSSIER_SCENARIOS)
        self._erreurs_scenarios = erreurs
        for scenario in scenarios:
            self._ajouter_scenario(scenario, rafraichir=False)
        self._rafraichir_liste_scenarios()
        if erreurs:
            for message in erreurs:
                print(f"[scenario ignoré] {message}", file=sys.stderr)

    def _ajouter_scenario(self, scenario: Scenario, rafraichir: bool = True) -> str:
        self._par_id[scenario.identifiant] = scenario
        self._scenarios = list(self._par_id.values())
        self._libelles = {}
        vus: set[str] = set()
        for element in self._scenarios:
            libelle = element.titre
            if libelle in vus:
                libelle = f"{element.titre} [{element.identifiant}]"
            vus.add(libelle)
            self._libelles[libelle] = element
        if rafraichir:
            self._rafraichir_liste_scenarios()
        for libelle, element in self._libelles.items():
            if element is scenario:
                return libelle
        return scenario.titre

    def _rafraichir_liste_scenarios(self) -> None:
        self.combo_scenario["values"] = list(self._libelles.keys())
        if self._libelles and self.combo_scenario.get() not in self._libelles:
            self.combo_scenario.set(next(iter(self._libelles)))

    def _scenario_courant(self) -> Scenario | None:
        return self._libelles.get(self.combo_scenario.get())

    def _afficher_aucun_scenario(self) -> None:
        self.var_prediction.set("Aucun scénario fictif valide n'a été trouvé dans le dossier scenarios/.")
        self.var_preuve.set("Corrigez le JSON ou importez un scénario valide.")
        self.var_statut.set("Importez un scénario JSON pour commencer.")
        self.var_verdict.set("Aucun scénario chargé.")
        self._activer_controles(False)
        self.bouton_lancer.config(state="disabled")

    def _decrire_scenario(self, scenario: Scenario) -> tuple[str, str]:
        categories_attendues = list(CATEGORIES)
        for nom in scenario.profil:
            if nom not in categories_attendues:
                categories_attendues.append(nom)

        morceaux: list[str] = []
        total = 0
        for nom in categories_attendues:
            if nom not in scenario.profil:
                morceaux.append(f"{nom} absent")
            else:
                nombre = len(scenario.profil[nom])
                total += nombre
                suffixe = " (vide)" if nombre == 0 else ""
                morceaux.append(f"{nom} {nombre}{suffixe}")

        nb_fichiers = len(scenario.fichiers)
        nb_tentatives = nb_fichiers * scenario.tentatives_par_fichier
        prediction = (
            f"Profil : {_pluriel(total, 'entrée')} — " + ", ".join(morceaux) + "\n"
            f"Blocages : {_pluriel(nb_tentatives, 'tentative')} → "
            f"{_pluriel(nb_fichiers, 'changement réel', 'changements réels')} → "
            f"{_pluriel(nb_fichiers, 'fichier bloqué', 'fichiers bloqués')}\n"
            f"Restauration : {_pluriel(nb_fichiers, 'fichier')} → 0 bloqué\n"
            f"Verdict attendu : état initial rétabli"
        )
        preuve = (
            f"Preuve attendue : BLOQUER → OK puis DEJA_BLOQUE ; compteurs "
            f"[disponibles={nb_fichiers};bloques={nb_fichiers}] après blocages ; "
            f"VERIFICATION → OK:etat_initial_retabli."
        )
        return prediction, preuve

    def _importer_scenario(self) -> None:
        if self._en_cours:
            return
        chemin = filedialog.askopenfilename(
            parent=self.root,
            title="Importer un scénario fictif (JSON)",
            initialdir=str(DOSSIER_SCENARIOS),
            filetypes=[("Scénarios JSON", "*.json"), ("Tous les fichiers", "*.*")],
        )
        if not chemin:
            return
        try:
            scenario = charger_scenario(chemin)
        except ScenarioError as exc:
            messagebox.showerror("Scénario invalide", str(exc), parent=self.root)
            return
        libelle = self._ajouter_scenario(scenario)
        self._rafraichir_liste_scenarios()
        self.combo_scenario.set(libelle)
        self._scenario_selectionne()
        self.var_statut.set(f"Scénario importé : {Path(chemin).name}")

    # -------------------------------------------------------- calculatrice

    def _appuyer_calculatrice(self, touche: str) -> None:
        self.calculatrice.appuyer(touche)
        self.var_affichage.set(self.calculatrice.affichage)

    def _sur_touche_clavier(self, evenement: tk.Event[Any]) -> str | None:
        focus = self.root.focus_get()
        if isinstance(focus, ttk.Combobox):
            return None
        touche = self.calculatrice.touche_depuis_clavier(evenement.char, evenement.keysym)
        if touche is None:
            return None
        self._appuyer_calculatrice(touche)
        return "break"

    # ------------------------------------------------------- etat/cartes

    def _style_banniere(self, genre: str) -> None:
        styles = {
            "neutre": (PANNEAU_2, "#9fb3cc"),
            "info": ("#15294a", "#bfdbfe"),
            "succes": (VERT_FOND, "#bbf7d0"),
            "echec": (ROUGE_FOND, "#fecaca"),
        }
        fond, couleur = styles.get(genre, styles["neutre"])
        self.banniere_verdict.configure(bg=fond, fg=couleur)

    def _activer_controles(self, actif: bool) -> None:
        etat = "normal" if actif else "disabled"
        self.bouton_lancer.configure(state=etat if self.simulateur is not None else "disabled")
        self.bouton_reinitialiser.configure(state=etat)
        self.bouton_importer.configure(state=etat)
        self.combo_scenario.configure(state="readonly" if actif else "disabled")
        export_actif = (
            actif and self.simulateur is not None and bool(self.simulateur.journal)
        )
        self.bouton_exporter.configure(state="normal" if export_actif else "disabled")

    def _construire_cartes(self, fichiers: tuple[FichierFictif, ...]) -> None:
        for enfant in self._inner_fichiers.winfo_children():
            enfant.destroy()
        self._cartes = {}
        self._contenus_fictifs = {}

        if not fichiers:
            tk.Label(
                self._inner_fichiers,
                text="Aucun fichier fictif dans ce scénario.",
                font=(self.police, 8),
                bg=PANNEAU,
                fg=TEXTE_FAIBLE,
                anchor="w",
            ).grid(row=0, column=0, sticky="w", padx=10, pady=16)
            self._canvas_fichiers.configure(height=52)
            self._inner_fichiers.update_idletasks()
            self._canvas_fichiers.configure(
                scrollregion=self._canvas_fichiers.bbox("all")
            )
            return

        nb_colonnes = min(3, max(1, len(fichiers)))
        for colonne in range(nb_colonnes):
            self._inner_fichiers.grid_columnconfigure(colonne, weight=1, uniform="carte")

        for index, fichier in enumerate(fichiers):
            ligne, colonne = divmod(index, nb_colonnes)
            self._contenus_fictifs[fichier.identifiant] = (
                fichier.contenu or "Contenu fictif en mémoire"
            )
            carte = tk.Frame(
                self._inner_fichiers,
                bg=CARTE,
                highlightbackground=BORDURE,
                highlightthickness=1,
            )
            carte.grid(row=ligne, column=colonne, sticky="nsew", padx=4, pady=4)

            entete = tk.Frame(carte, bg=CARTE)
            entete.pack(fill="x", padx=10, pady=(6, 0))
            tk.Label(
                entete,
                text=fichier.identifiant,
                font=(self.police_mono, 8, "bold"),
                bg=CARTE,
                fg="#f1f5f9",
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            badge = tk.Label(
                entete,
                text="DISPONIBLE",
                font=(self.police, 6, "bold"),
                bg=VERT_FOND,
                fg=VERT_CLAIR,
                padx=5,
                pady=1,
            )
            badge.pack(side="right")

            description = tk.Label(
                carte,
                text=fichier.description or "Fichier fictif",
                font=(self.police, 8),
                bg=CARTE,
                fg="#9fb3cc",
                anchor="w",
                justify="left",
            )
            description.pack(fill="x", padx=10)

            contenu = tk.Label(
                carte,
                text=self._contenus_fictifs[fichier.identifiant],
                font=(self.police, 8),
                bg=CARTE,
                fg=TEXTE_FAIBLE,
                anchor="w",
                justify="left",
                wraplength=200,
            )
            contenu.pack(fill="x", padx=10, pady=(1, 6))

            self._cartes[fichier.identifiant] = {
                "carte": carte,
                "badge": badge,
                "contenu": contenu,
                "description": description,
            }

        nb_lignes = (len(fichiers) + nb_colonnes - 1) // nb_colonnes
        self._canvas_fichiers.configure(height=nb_lignes * 86 + 4)
        self._inner_fichiers.update_idletasks()
        self._canvas_fichiers.configure(scrollregion=self._canvas_fichiers.bbox("all"))

    def _maj_cartes(self) -> None:
        if self.simulateur is None:
            return
        etats = self.simulateur.etats
        for identifiant, widgets in self._cartes.items():
            etat = etats.get(identifiant, ETAT_DISPONIBLE)
            if etat == ETAT_BLOQUE:
                widgets["badge"].configure(text="BLOQUÉ", bg=ROUGE_FOND, fg=ROUGE_CLAIR)
                widgets["carte"].configure(highlightbackground="#7f1d1d")
                widgets["contenu"].configure(text="•••••• contenu fictif verrouillé", fg=ROUGE_CLAIR)
            else:
                widgets["badge"].configure(text="DISPONIBLE", bg=VERT_FOND, fg=VERT_CLAIR)
                widgets["carte"].configure(highlightbackground=BORDURE)
                widgets["contenu"].configure(
                    text=self._contenus_fictifs.get(identifiant, "Contenu fictif en mémoire"),
                    fg=TEXTE_FAIBLE,
                )

    def _maj_tuiles(self) -> None:
        scenario = self._scenario_courant()
        if scenario is None or self.simulateur is None:
            for tuile in self._tuiles.values():
                tuile["valeur"].configure(text="—", fg=TEXTE)
                tuile["sous"].configure(text="")
            return

        total = sum(len(entrees) for entrees in scenario.profil.values())
        presentes = sum(1 for nom in CATEGORIES if nom in scenario.profil)
        absentes = sum(1 for nom in CATEGORIES if nom not in scenario.profil)
        sous_profil = f"{_pluriel(presentes, 'catégorie')} sur 3"
        if absentes:
            sous_profil += f" · {_pluriel(absentes, 'absente')}"

        compteurs = self.simulateur.compteurs()
        self._tuiles["profil"]["valeur"].configure(text=_pluriel(total, "entrée"))
        self._tuiles["profil"]["sous"].configure(text=sous_profil)

        self._tuiles["disponibles"]["valeur"].configure(
            text=f"{compteurs['disponibles']} / {compteurs['total_fichiers']}"
        )
        self._tuiles["disponibles"]["sous"].configure(
            text="retour à l'état initial" if self.simulateur.termine else "état courant"
        )

        self._tuiles["bloques"]["valeur"].configure(
            text=str(compteurs["bloques"]),
            fg=ROUGE_CLAIR if compteurs["bloques"] else VERT_CLAIR,
        )
        self._tuiles["bloques"]["sous"].configure(text="fichiers distincts")

        self._tuiles["tentatives"]["valeur"].configure(
            text=f"{compteurs['tentatives_blocage']} / {compteurs['changements_reels']}"
        )
        self._tuiles["tentatives"]["sous"].configure(text="tentatives / effets réels")

    # ----------------------------------------------------------- journal

    @staticmethod
    def _tag_evenement(evenement: dict[str, Any]) -> str:
        resultat = str(evenement.get("resultat", ""))
        if resultat.startswith("OK:"):
            return "ok"
        if resultat.startswith("DEJA_"):
            return "deja"
        if resultat.startswith("ECHEC"):
            return "echec"
        return "info"

    def _afficher_nouveaux_evenements(self) -> None:
        if self.simulateur is None:
            return
        journal = self.simulateur.journal
        for evenement in journal[self._journal_affiche :]:
            heure = str(evenement["heure"])
            heure_courte = heure[11:23] if len(heure) >= 23 else heure
            self.tableau_journal.insert(
                "",
                "end",
                iid=str(evenement["seq"]),
                values=(
                    f"{evenement['seq']:02d}",
                    heure_courte,
                    evenement["action"],
                    evenement["id"],
                    evenement["resultat"],
                ),
                tags=(self._tag_evenement(evenement),),
            )
        self._journal_affiche = len(journal)
        enfants = self.tableau_journal.get_children()
        if enfants:
            self.tableau_journal.see(enfants[-1])

    def _maj_integrite(self) -> None:
        if self.simulateur is None or not self.simulateur.journal:
            self.var_integrite.set("Intégrité : en attente")
            self.label_integrite.configure(fg=TEXTE_FAIBLE)
            return
        journal = self.simulateur.journal
        valide = verifier_chaine_journal(journal)
        if not valide:
            self.var_integrite.set("✗ Chaîne d'intégrité rompue")
            self.label_integrite.configure(fg=ROUGE_CLAIR)
        elif self.simulateur.termine:
            self.var_integrite.set(f"✓ Chaîne SHA-256 valide · {len(journal)} événements")
            self.label_integrite.configure(fg=VERT_CLAIR)
        else:
            self.var_integrite.set(f"Chaîne SHA-256 en cours · {len(journal)} événements")
            self.label_integrite.configure(fg="#9fb3cc")

    # ---------------------------------------------------------- simulation

    def _annuler_animation(self) -> None:
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        self._en_cours = False

    def _scenario_selectionne(self, _evenement: Any = None) -> None:
        if self._en_cours:
            return
        self.reinitialiser_simulation()

    def reinitialiser_simulation(self) -> None:
        if self._en_cours:
            return
        self._annuler_animation()
        if hasattr(self, "tableau_journal"):
            self.tableau_journal.delete(*self.tableau_journal.get_children())

        scenario = self._scenario_courant()
        self._plan = []
        self._index_plan = 0
        self._journal_affiche = 0

        if scenario is None:
            self.simulateur = None
            self._construire_cartes(())
            self._maj_tuiles()
            self._maj_integrite()
            self._afficher_aucun_scenario()
            return

        self.simulateur = SilentIncidentSimulator(scenario)
        self._construire_cartes(scenario.fichiers)
        prediction, preuve = self._decrire_scenario(scenario)
        self.var_prediction.set(prediction)
        self.var_preuve.set(preuve)
        self.var_export.set("Aucun export pour l'instant.")
        self.label_export.configure(fg=TEXTE_FAIBLE)
        self.var_verdict.set(
            "Prêt · la prédiction est affichée à gauche ; lancez la simulation pour produire les preuves."
        )
        self._style_banniere("neutre")
        self.var_statut.set("Prêt. Vérifiez la prédiction, puis lancez la simulation.")
        self._maj_cartes()
        self._maj_tuiles()
        self._maj_integrite()
        self._activer_controles(True)

    def lancer_simulation(self) -> None:
        if self._en_cours:
            return
        scenario = self._scenario_courant()
        if scenario is None:
            return
        self.reinitialiser_simulation()
        if self.simulateur is None:
            return
        self._plan = self.simulateur.plan_simulation()
        self._index_plan = 0
        self._en_cours = True
        self._activer_controles(False)
        self.var_verdict.set("Simulation en cours — lecture des événements fictifs…")
        self._style_banniere("info")
        self.var_statut.set("▶ Initialisation de la simulation…")
        self._after_id = self.root.after(80, self._executer_prochaine_etape)

    def _executer_prochaine_etape(self) -> None:
        self._after_id = None
        if not self._en_cours or self.simulateur is None:
            return
        if self._index_plan >= len(self._plan):
            self._terminer_simulation()
            return

        libelle, action = self._plan[self._index_plan]
        self._index_plan += 1
        try:
            action()
        except Exception as exc:  # garde-fou : l'interface ne doit jamais rester bloquee
            self._en_cours = False
            self._activer_controles(True)
            self.var_statut.set(f"Erreur pendant la simulation : {exc}")
            messagebox.showerror("Erreur de simulation", str(exc), parent=self.root)
            return

        self._afficher_nouveaux_evenements()
        self._maj_cartes()
        self._maj_tuiles()
        self._maj_integrite()
        self.var_statut.set(f"▶ {libelle}")
        self._after_id = self.root.after(
            self.DELAI_ETAPE_MS, self._executer_prochaine_etape
        )

    def _terminer_simulation(self) -> None:
        self._after_id = None
        self._en_cours = False
        if self.simulateur is None:
            return
        self._afficher_nouveaux_evenements()
        self._maj_cartes()
        self._maj_tuiles()
        self._maj_integrite()
        self._activer_controles(True)

        valide = verifier_chaine_journal(self.simulateur.journal)
        compteurs = self.simulateur.compteurs()
        verdict = self.simulateur.verdict or ""
        if verdict.startswith("OK") and valide:
            self.var_verdict.set(
                f"✓ {verdict} · {_pluriel(compteurs['disponibles'], 'fichier')} disponible"
                f"{'s' if compteurs['disponibles'] > 1 else ''}, "
                f"{_pluriel(compteurs['bloques'], 'fichier')} bloqué"
                f"{'s' if compteurs['bloques'] > 1 else ''} · journal intègre "
                f"({len(self.simulateur.journal)} événements)"
            )
            self._style_banniere("succes")
            self.var_statut.set("Terminé : état initial rétabli. Le journal peut être exporté.")
        else:
            self.var_verdict.set(
                "✗ Échec de la vérification : l'état initial n'est pas rétabli ou le journal est altéré."
            )
            self._style_banniere("echec")
            self.var_statut.set("Terminé avec échec : consultez le journal.")

    # ------------------------------------------------------------- export

    def exporter_journal(self) -> None:
        if self._en_cours or self.simulateur is None or not self.simulateur.journal:
            messagebox.showinfo(
                "Journal vide",
                "Lancez d'abord une simulation pour produire un journal.",
                parent=self.root,
            )
            return
        try:
            chemin_txt, chemin_json = self.simulateur.exporter_journal(DOSSIER_LOGS)
        except OSError as exc:
            messagebox.showerror(
                "Export impossible",
                f"Impossible d'écrire dans {DOSSIER_LOGS} :\n{exc}",
                parent=self.root,
            )
            return
        self.var_export.set(
            f"Exporté : logs/{chemin_txt.name}  +  logs/{chemin_json.name}"
        )
        self.label_export.configure(fg=VERT_CLAIR)
        self.var_statut.set("Journal exporté (TXT + JSON) dans le dossier logs/.")

    # ------------------------------------------------------------- divers

    def _lier_evenements(self) -> None:
        self.combo_scenario.bind("<<ComboboxSelected>>", self._scenario_selectionne)
        self.root.bind("<Key>", self._sur_touche_clavier)
        self.root.protocol("WM_DELETE_WINDOW", self.fermer)

    def fermer(self) -> None:
        self._annuler_animation()
        self.root.destroy()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    root = tk.Tk()
    Application(root)
    root.mainloop()


if __name__ == "__main__":
    main()
