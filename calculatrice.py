"""Calculatrice sure (sans eval) et logique d'etat testable sans Tkinter.

L'expression est analysee avec le module standard ast : seuls les nombres et
les operateurs arithmetiques + - * / ( ) sont acceptes. Aucun nom, appel de
fonction, attribut ou import ne peut etre execute.
"""

from __future__ import annotations

import ast
import math
from typing import Union

Nombre = Union[int, float]

MAX_LONGUEUR_EXPRESSION = 120
MAX_EXPOSANT = 64
MAX_BITS_ENTIER = 1024  # environ 308 chiffres : au-dela, resultat hors limites

CARACTERES_AUTORISES = frozenset("0123456789.+-*/() eE")
OPERATEURS = "+-*/"
SYMBOLES_AFFICHAGE = {"*": "×", "/": "÷", "-": "−"}
OPERATEURS_BINAIRES = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
}
OPERATEURS_UNAIRES = {
    ast.UAdd: lambda a: +a,
    ast.USub: lambda a: -a,
}


class CalculatorError(ValueError):
    """Expression refusée ou calcul impossible."""


def _verifier_nombre(valeur: object) -> Nombre:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        raise CalculatorError("Résultat non numérique.")
    if isinstance(valeur, float) and not math.isfinite(valeur):
        raise CalculatorError("Résultat hors limites.")
    if isinstance(valeur, int) and valeur.bit_length() > MAX_BITS_ENTIER:
        raise CalculatorError("Résultat hors limites.")
    return valeur


def _appliquer_puissance(gauche: Nombre, droite: Nombre) -> Nombre:
    if abs(droite) > MAX_EXPOSANT:
        raise CalculatorError(f"Exposant trop grand (limite : {MAX_EXPOSANT}).")
    if gauche == 0 and droite < 0:
        raise CalculatorError("Division par zéro.")
    if abs(gauche) > 1e6 and droite > 1:
        raise CalculatorError("Résultat hors limites.")
    resultat = gauche**droite
    if isinstance(resultat, complex):
        raise CalculatorError("Résultat non réel.")
    return _verifier_nombre(resultat)


class _EvaluateurAdmissible(ast.NodeVisitor):
    def generic_visit(self, node: ast.AST) -> None:
        raise CalculatorError("Expression non autorisée (nombres et + − × ÷ ( ) uniquement).")

    def visit_Constant(self, node: ast.Constant) -> Nombre:
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise CalculatorError("Seuls les nombres sont autorisés.")
        return _verifier_nombre(node.value)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Nombre:
        operateur = OPERATEURS_UNAIRES.get(type(node.op))
        if operateur is None:
            raise CalculatorError("Opérateur unaire non autorisé.")
        return operateur(self.visit(node.operand))

    def visit_BinOp(self, node: ast.BinOp) -> Nombre:
        gauche = self.visit(node.left)
        droite = self.visit(node.right)
        if isinstance(node.op, ast.Pow):
            return _appliquer_puissance(gauche, droite)
        operateur = OPERATEURS_BINAIRES.get(type(node.op))
        if operateur is None:
            raise CalculatorError("Opérateur non autorisé.")
        try:
            resultat = operateur(gauche, droite)
        except ZeroDivisionError:
            raise CalculatorError("Division par zéro.") from None
        return _verifier_nombre(resultat)


def evaluer_expression(expression: str) -> Nombre:
    """Evalue une expression arithmetique sans utiliser eval()/exec()."""

    if not isinstance(expression, str):
        raise CalculatorError("Expression invalide.")
    texte = expression.strip()
    if not texte:
        raise CalculatorError("Expression vide.")
    if len(texte) > MAX_LONGUEUR_EXPRESSION:
        raise CalculatorError(
            f"Expression trop longue ({MAX_LONGUEUR_EXPRESSION} caractères maximum)."
        )
    if any(caractere not in CARACTERES_AUTORISES for caractere in texte):
        raise CalculatorError("Caractère interdit.")

    try:
        arbre = ast.parse(texte, mode="eval")
    except (SyntaxError, ValueError):
        raise CalculatorError("Expression invalide.") from None

    try:
        resultat = _EvaluateurAdmissible().visit(arbre.body)
    except CalculatorError:
        raise
    except ZeroDivisionError:
        raise CalculatorError("Division par zéro.") from None
    except OverflowError:
        raise CalculatorError("Résultat hors limites.") from None
    except (ValueError, TypeError):
        raise CalculatorError("Expression invalide.") from None
    return _verifier_nombre(resultat)


def formater_resultat(valeur: Nombre) -> str:
    """Formate un resultat de facon lisible et reutilisable dans l'expression."""

    if isinstance(valeur, int):
        if abs(valeur) < 10**15:
            return str(valeur)
        valeur = float(valeur)
    if valeur == 0:
        return "0"
    if abs(valeur) >= 1e15 or abs(valeur) < 1e-9:
        return f"{valeur:.10g}"
    if float(valeur).is_integer():
        return str(int(valeur))
    return f"{valeur:.12g}"


def formater_expression(expression: str) -> str:
    """Remplace les operateurs ASCII par de beaux symboles pour l'affichage."""

    if not expression:
        return "0"
    affichage = expression.replace("*", "×").replace("/", "÷")
    # Le signe moins n'est remplace que s'il n'est pas deja un exposant scientifique.
    caracteres = []
    for indice, caractere in enumerate(affichage):
        if caractere == "-" and not (
            indice > 0 and affichage[indice - 1] in "eE"
        ):
            caracteres.append("−")
        else:
            caracteres.append(caractere)
    return "".join(caracteres)


class Calculatrice:
    """Etat d'une calculatrice simple, independant de l'interface graphique.

    Touches acceptees par appuyer() :
    '0'..'9', '.', '+', '-', '*', '/', '(', ')', 'C', 'BACK', 'SIGN', '='.
    """

    TOUCHES_EFFACEMENT = ("C",)
    TOUCHES_OPERATEUR = ("+", "-", "*", "/")
    TOUCHES_CHIFFRE = tuple("0123456789")

    def __init__(self) -> None:
        self.expression = ""
        self.message = ""
        self.en_erreur = False
        self.resultat_affiche = False

    # ----------------------------------------------------------- affichage

    @property
    def affichage(self) -> str:
        if self.en_erreur:
            return "Erreur"
        return formater_expression(self.expression)

    def reinitialiser(self) -> None:
        self.expression = ""
        self.message = ""
        self.en_erreur = False
        self.resultat_affiche = False

    # -------------------------------------------------------------- outils

    def _dernier_segment(self) -> str:
        """Retourne le nombre en cours de saisie (apres le dernier operateur)."""

        for indice in range(len(self.expression) - 1, -1, -1):
            if self.expression[indice] in "+-*/()":
                return self.expression[indice + 1 :]
        return self.expression

    def _dernier_caractere(self) -> str:
        return self.expression[-1] if self.expression else ""

    def _commencer_si_necessaire(self) -> None:
        if self.en_erreur:
            self.reinitialiser()

    # ----------------------------------------------------------- touches

    def appuyer(self, touche: str) -> None:
        if touche in self.TOUCHES_EFFACEMENT:
            self.reinitialiser()
            return
        if touche in ("BACK", "⌫"):
            self._effacer_un_caractere()
            return
        if touche == "=":
            self._evaluer()
            return
        if touche == "SIGN":
            self._changer_signe()
            return

        self._commencer_si_necessaire()
        if self.en_erreur:
            return

        if touche in self.TOUCHES_CHIFFRE:
            self._ajouter_chiffre(touche)
        elif touche == ".":
            self._ajouter_point()
        elif touche == "(":
            self._ajouter_parenthese_ouvrante()
        elif touche == ")":
            self._ajouter_parenthese_fermante()
        elif touche in self.TOUCHES_OPERATEUR:
            self._ajouter_operateur(touche)

    def _effacer_un_caractere(self) -> None:
        if self.en_erreur:
            self.reinitialiser()
            return
        if self.resultat_affiche:
            self.expression = ""
            self.resultat_affiche = False
        else:
            self.expression = self.expression[:-1]
        self.message = ""

    def _evaluer(self) -> None:
        if self.en_erreur:
            return
        texte = self.expression.strip()
        if not texte:
            return
        try:
            valeur = evaluer_expression(texte)
        except CalculatorError as exc:
            self.expression = ""
            self.en_erreur = True
            self.resultat_affiche = False
            self.message = str(exc)
            return
        resultat = formater_resultat(valeur)
        self.message = f"{formater_expression(texte)} = {formater_expression(resultat)}"
        self.expression = resultat
        self.en_erreur = False
        self.resultat_affiche = True

    def _changer_signe(self) -> None:
        self._commencer_si_necessaire()
        if self.en_erreur:
            return
        if self.resultat_affiche:
            if self.expression.startswith("-"):
                self.expression = self.expression[1:]
            elif self.expression:
                self.expression = "-" + self.expression
            self.resultat_affiche = False
        elif not self.expression:
            self.expression = "-"
        elif self.expression.startswith("-"):
            self.expression = self.expression[1:]
        else:
            self.expression = "-" + self.expression
        self.message = ""

    def _ajouter_chiffre(self, chiffre: str) -> None:
        if self.resultat_affiche:
            self.expression = chiffre
            self.resultat_affiche = False
            self.message = ""
            return
        dernier = self._dernier_caractere()
        segment = self._dernier_segment()
        if segment == "0":
            # Evite les nombres avec zero initial (01, 00...) refuses par Python.
            if chiffre == "0":
                return
            self.expression = self.expression[:-1] + chiffre
        elif dernier == ")":
            self.expression += "*" + chiffre
        else:
            self.expression += chiffre
        self.message = ""

    def _ajouter_point(self) -> None:
        if self.resultat_affiche:
            self.expression = "0."
            self.resultat_affiche = False
            self.message = ""
            return
        segment = self._dernier_segment()
        if "." in segment:
            return
        if segment == "" or segment == "-":
            self.expression += "0."
        else:
            self.expression += "."

    def _ajouter_parenthese_ouvrante(self) -> None:
        if self.resultat_affiche:
            self.expression = "("
            self.resultat_affiche = False
            self.message = ""
            return
        dernier = self._dernier_caractere()
        if dernier and (dernier.isdigit() or dernier == ")"):
            self.expression += "*("
        else:
            self.expression += "("
        self.message = ""

    def _ajouter_parenthese_fermante(self) -> None:
        if self.resultat_affiche or self.en_erreur:
            return
        if self.expression.count("(") <= self.expression.count(")"):
            return
        dernier = self._dernier_caractere()
        if dernier in ("", "(", "+", "-", "*", "/"):
            return
        self.expression += ")"
        self.message = ""

    def _ajouter_operateur(self, operateur: str) -> None:
        if self.resultat_affiche:
            self.resultat_affiche = False
            self.message = ""
        elif not self.expression:
            if operateur == "-":
                self.expression = "-"
            return
        else:
            dernier = self._dernier_caractere()
            if dernier in self.TOUCHES_OPERATEUR:
                if operateur == "-" and dernier in "*/":
                    self.expression += "-"
                elif self.expression == "-" and operateur != "-":
                    return
                else:
                    self.expression = self.expression[:-1] + operateur
                self.message = ""
                return
            if dernier == "(" and operateur != "-":
                return
        self.expression += operateur
        self.message = ""

    # ----------------------------------------------------------- clavier

    @staticmethod
    def touche_depuis_clavier(caractere: str, keysym: str = "") -> str | None:
        """Traduit une touche clavier en touche logique, ou None si ignoree."""

        if keysym in ("Return", "KP_Enter"):
            return "="
        if keysym == "BackSpace":
            return "BACK"
        if keysym in ("Escape", "Delete"):
            return "C"
        if caractere in "0123456789.+-*/()":
            return caractere
        return None
