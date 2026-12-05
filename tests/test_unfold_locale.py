"""Contract evidence for the isolated RU/EN locale resolver."""

import ast
from pathlib import Path
import unittest

from unfold_locale import UnsupportedLocaleRoute, _platform_locale, resolve_locale


REPO = Path(__file__).resolve().parents[1]


class StringSubclass(str):
    pass


class LocaleTests(unittest.TestCase):
    def test_each_source_resolves_both_canonical_languages(self):
        for source in ("route", "manual", "saved", "platform"):
            for language in ("ru", "en"):
                with self.subTest(source=source, language=language):
                    result = resolve_locale(**{source: language})
                    self.assertIs(type(result), str)
                    self.assertEqual(result, language)

    def test_every_precedence_pair_and_route_manual_conflict(self):
        sources = ("route", "manual", "saved", "platform")
        for index, higher in enumerate(sources):
            for lower in sources[index + 1:]:
                for first, second in (("ru", "en"), ("en", "ru")):
                    with self.subTest(higher=higher, lower=lower, expected=first):
                        self.assertEqual(resolve_locale(**{higher: first, lower: second}), first)
        self.assertEqual(resolve_locale(route="ru", manual="en", saved="en", platform="en-US"), "ru")
        self.assertEqual(resolve_locale(manual="ru", saved="en", platform="en-US"), "ru")

    def test_absence_and_unsupported_signals_fall_back(self):
        self.assertEqual(resolve_locale(), "en")
        self.assertEqual(resolve_locale(route=None, manual=None, saved=None, platform=None), "en")
        self.assertEqual(resolve_locale(manual="de", saved="ru", platform="en-US"), "ru")
        self.assertEqual(resolve_locale(manual="RU", saved="ru-RU", platform="rU-kZ"), "ru")
        self.assertEqual(resolve_locale(manual="", saved=False, platform="fr-CA"), "en")

    def test_platform_accepts_bounded_ascii_regional_tags(self):
        for tag, expected in (
            ("RU", "ru"), ("Ru-rU", "ru"), ("ru-KZ", "ru"),
            ("EN", "en"), ("eN-uS", "en"), ("en-GB", "en"), ("en-001", "en"),
        ):
            with self.subTest(tag=tag):
                self.assertEqual(_platform_locale(tag), expected)
                self.assertEqual(resolve_locale(platform=tag), expected)

    def test_invalid_platform_signals_are_ignored(self):
        for invalid in (
            "", "rus", "ruru", "ru_RU", "ru-", "-ru", "ru--RU", "ru-R",
            "ru-RUS", "ru-01", "ru-R1", "ru-Cyrl-RU", "ru-RU-extra", "ru-" + "a" * 4096,
            "ru-RU, en;q=0.8", " ru", "ru\n", "/ru", "rŭ", "ru-ＲＵ", "ru-١٢٣",
            42, True, b"ru", ["ru"], StringSubclass("ru"),
        ):
            with self.subTest(invalid=type(invalid).__name__, sample=repr(invalid)[:32]):
                self.assertIsNone(_platform_locale(invalid))
                self.assertEqual(resolve_locale(platform=invalid), "en")

    def test_manual_and_saved_accept_only_exact_canonical_preferences(self):
        for invalid in ("", "RU", "ru-RU", "ru_RU", "ru ", "de", False, b"ru", StringSubclass("ru")):
            with self.subTest(invalid=invalid):
                self.assertEqual(resolve_locale(manual=invalid, saved="en", platform="ru"), "en")
                self.assertEqual(resolve_locale(saved=invalid, platform="en"), "en")
        self.assertEqual(resolve_locale(saved="ru", platform="en"), "ru")

    def test_invalid_explicit_route_never_falls_back(self):
        for invalid in ("", "de", "RU", "ru-RU", "/ru", "%72u", "ru ", True, b"ru", StringSubclass("ru")):
            with self.subTest(invalid=invalid), self.assertRaises(UnsupportedLocaleRoute):
                resolve_locale(route=invalid, manual="ru", saved="en", platform="ru-RU")

    def test_result_is_deterministic_and_contains_only_language(self):
        for tag in ("ru-RU", "ru-KZ", "RU-us"):
            with self.subTest(tag=tag):
                self.assertEqual(
                    [resolve_locale(platform=tag), resolve_locale(platform=tag)],
                    ["ru", "ru"],
                )
        self.assertEqual(resolve_locale(platform="en-RU"), "en")
        self.assertEqual(resolve_locale(), "en")
        with self.assertRaises(TypeError):
            resolve_locale(region="RU")

    def test_module_and_live_surfaces_are_isolated(self):
        tree = ast.parse((REPO / "unfold_locale.py").read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue(all(name.name in {"re", "typing"} for name in node.names))
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                self.assertIn(node.module, {"re", "typing"})
        files = [REPO / name for name in ("main.py", "config.py", "unfold_identity.py", ".dockerignore")]
        for directory in ("api", "services"):
            files.extend((REPO / directory).rglob("*.py"))
        files.extend((REPO / "miniapp").glob("*.html"))
        for extension in (".ts", ".tsx", ".js", ".mjs", ".html"):
            files.extend((REPO / "miniapp" / "src").rglob(f"*{extension}"))
        for path in files:
            with self.subTest(path=path.relative_to(REPO)):
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"\bunfold_locale\b|\bUnfoldLocale\b")
