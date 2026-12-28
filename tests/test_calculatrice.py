"""Tests de la calculatrice sure et de la logique d'etat."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))

from calculatrice import (
    Calculatrice,
    CalculatorError,
    evaluer_expression,
    formater_expression,
    formater_resultat,
)


class TestEvaluateur(unittest.TestCase):
    def test_operations_de_base(self) -> None:
        self.assertEqual(evaluer_expression("2+2"), 4)
        self.assertEqual(evaluer_expression("12+7"), 19)
        self.assertEqual(evaluer_expression("100/4"), 25.0)
        self.assertEqual(evaluer_expression("7-10"), -3)
        self.assertEqual(evaluer_expression("6*7"), 42)

    def test_priorites_et_parentheses(self) -> None:
        self.assertEqual(evaluer_expression("2+3*4"), 14)
        self.assertEqual(evaluer_expression("(2+3)*4"), 20)
        self.assertEqual(evaluer_expression("2*(3+(4-1))"), 12)

    def test_unaires_decimales_puissances(self) -> None:
        self.assertEqual(evaluer_expression("-5+2"), -3)
        self.assertEqual(evaluer_expression("+7"), 7)
        self.assertAlmostEqual(evaluer_expression("0.1+0.2"), 0.30000000000000004)
        self.assertEqual(evaluer_expression("2**10"), 1024)
        self.assertEqual(evaluer_expression("9**0.5"), 3.0)
        self.assertAlmostEqual(evaluer_expression("1e2+1"), 101.0)

    def test_espaces_acceptes(self) -> None:
        self.assertEqual(evaluer_expression("  2 + 3 * 4  "), 14)

    def test_expression_vide_refusee(self) -> None:
        for expression in ("", "   "):
            with self.assertRaises(CalculatorError):
                evaluer_expression(expression)

    def test_injection_et_noms_refuses(self) -> None:
        expressions_dangereuses = [
            "__import__('os').system('echo pwned')",
            "open('secret.txt')",
            "().__class__.__bases__",
            "(1).real",
            "lambda: 1",
            "1 if 1 else 2",
            "1 < 2",
            "x + 1",
            "[1, 2, 3]",
            "'abc'",
            "1; import os",
        ]
        for expression in expressions_dangereuses:
            with self.subTest(expression=expression):
                with self.assertRaises(CalculatorError):
                    evaluer_expression(expression)

    def test_caracteres_interdits(self) -> None:
        for expression in ("2^3", "2%3", "3//2", "2&3", "2=3", "abc"):
            with self.subTest(expression=expression):
                with self.assertRaises(CalculatorError):
                    evaluer_expression(expression)

    def test_erreurs_arithmetiques(self) -> None:
        with self.assertRaisesRegex(CalculatorError, "Division par zéro"):
            evaluer_expression("1/0")
        with self.assertRaisesRegex(CalculatorError, "Division par zéro"):
            evaluer_expression("0**-1")
        with self.assertRaisesRegex(CalculatorError, "Exposant trop grand"):
            evaluer_expression("2**1000")
        with self.assertRaisesRegex(CalculatorError, "Résultat non réel"):
            evaluer_expression("(-1)**0.5")
        with self.assertRaisesRegex(CalculatorError, "hors limites"):
            evaluer_expression("1e999")

    def test_expression_trop_longue(self) -> None:
        with self.assertRaisesRegex(CalculatorError, "trop longue"):
            evaluer_expression("1+" * 70 + "1")

    def test_expression_syntaxiquement_invalide(self) -> None:
        for expression in ("1+", "2**", "((2+3)", "2++", "01"):
            with self.subTest(expression=expression):
                with self.assertRaises(CalculatorError):
                    evaluer_expression(expression)


class TestFormats(unittest.TestCase):
    def test_formater_resultat(self) -> None:
        self.assertEqual(formater_resultat(19), "19")
        self.assertEqual(formater_resultat(-3), "-3")
        self.assertEqual(formater_resultat(25.0), "25")
        self.assertEqual(formater_resultat(0.30000000000000004), "0.3")
        self.assertEqual(formater_resultat(1 / 3), "0.333333333333")
        self.assertEqual(formater_resultat(2e20), "2e+20")

    def test_formater_expression(self) -> None:
        self.assertEqual(formater_expression(""), "0")
        self.assertEqual(formater_expression("2*3-4/2"), "2×3−4÷2")
        self.assertEqual(formater_expression("1e-9"), "1e-9")
        self.assertEqual(formater_expression("-5"), "−5")


class TestCalculatriceEtat(unittest.TestCase):
    def setUp(self) -> None:
        self.calc = Calculatrice()

    def taper(self, texte: str) -> None:
        for caractere in texte:
            self.calc.appuyer(caractere)

    def test_addition_simple(self) -> None:
        self.taper("12+7=")
        self.assertEqual(self.calc.affichage, "19")
        self.assertEqual(self.calc.message, "12+7 = 19")
        self.assertTrue(self.calc.resultat_affiche)

    def test_division_decimale(self) -> None:
        self.taper("100/4=")
        self.assertEqual(self.calc.affichage, "25")
        self.taper("1/3=")
        self.assertEqual(self.calc.affichage, "0.333333333333")

    def test_continuite_apres_resultat(self) -> None:
        self.taper("2+2=")
        self.taper("*3=")
        self.assertEqual(self.calc.affichage, "12")
        self.taper("7")
        self.assertEqual(self.calc.affichage, "7")

    def test_parentheses_et_multiplication_implicite(self) -> None:
        self.taper("(2+3)*4=")
        self.assertEqual(self.calc.affichage, "20")
        self.calc.appuyer("C")
        self.taper("2(3+4)=")
        self.assertEqual(self.calc.affichage, "14")

    def test_garde_parentheses_et_operateurs(self) -> None:
        self.taper("2++")
        self.assertEqual(self.calc.expression, "2+")
        self.taper("*")
        self.assertEqual(self.calc.expression, "2*")
        self.calc.appuyer("C")
        self.taper("5*-")
        self.assertEqual(self.calc.expression, "5*-")
        self.taper("2=")
        self.assertEqual(self.calc.expression, "-10")
        self.assertEqual(self.calc.affichage, "−10")
        self.calc.appuyer("C")
        self.taper(")5")
        self.assertEqual(self.calc.expression, "5")
        self.taper("((2)")
        self.assertEqual(self.calc.expression, "5*((2)")
        self.taper(")")
        self.assertEqual(self.calc.expression, "5*((2))")
        self.calc.appuyer(")")
        self.assertEqual(self.calc.expression, "5*((2))")
        self.taper("=")
        self.assertEqual(self.calc.affichage, "10")

    def test_gestion_zero_et_point(self) -> None:
        self.taper("0")
        self.taper("0")
        self.assertEqual(self.calc.expression, "0")
        self.taper("5")
        self.assertEqual(self.calc.expression, "5")
        self.calc.appuyer("C")
        self.taper(".5")
        self.assertEqual(self.calc.expression, "0.5")
        self.calc.appuyer(".")
        self.assertEqual(self.calc.expression, "0.5")
        self.calc.appuyer("=")
        self.assertEqual(self.calc.affichage, "0.5")

    def test_changement_de_signe(self) -> None:
        self.taper("5")
        self.calc.appuyer("SIGN")
        self.assertEqual(self.calc.expression, "-5")
        self.calc.appuyer("SIGN")
        self.assertEqual(self.calc.expression, "5")
        self.calc.appuyer("SIGN")
        self.calc.appuyer("=")
        self.assertEqual(self.calc.expression, "-5")
        self.assertEqual(self.calc.affichage, "−5")

    def test_effacement_et_backspace(self) -> None:
        self.taper("123")
        self.calc.appuyer("BACK")
        self.assertEqual(self.calc.affichage, "12")
        self.calc.appuyer("C")
        self.assertEqual(self.calc.affichage, "0")
        self.taper("2+3=")
        self.calc.appuyer("BACK")
        self.assertEqual(self.calc.affichage, "0")

    def test_erreur_puis_reprise(self) -> None:
        self.taper("1/0=")
        self.assertEqual(self.calc.affichage, "Erreur")
        self.assertIn("Division par zéro", self.calc.message)
        self.assertTrue(self.calc.en_erreur)
        self.calc.appuyer("=")
        self.assertTrue(self.calc.en_erreur)
        self.taper("7")
        self.assertEqual(self.calc.affichage, "7")
        self.assertFalse(self.calc.en_erreur)
        self.calc.appuyer("C")
        self.taper("1+*")
        self.calc.appuyer("=")
        self.assertEqual(self.calc.affichage, "Erreur")
        self.calc.appuyer("BACK")
        self.assertEqual(self.calc.affichage, "0")

    def test_touches_inconnues_ignorees(self) -> None:
        self.taper("2")
        self.calc.appuyer("inconnue")
        self.assertEqual(self.calc.affichage, "2")

    def test_touches_clavier(self) -> None:
        self.assertEqual(Calculatrice.touche_depuis_clavier("\r", "Return"), "=")
        self.assertEqual(Calculatrice.touche_depuis_clavier("", "BackSpace"), "BACK")
        self.assertEqual(Calculatrice.touche_depuis_clavier("", "Escape"), "C")
        self.assertEqual(Calculatrice.touche_depuis_clavier("*", "8"), "*")
        self.assertIsNone(Calculatrice.touche_depuis_clavier("x", "x"))


if __name__ == "__main__":
    unittest.main()
