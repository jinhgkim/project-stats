import unittest

from tests_browser import base, fixture

# Scores from projstats/page/match.js: 0 whole word, 1 start, 2 inside, 3 or 4
# for one or two typos, None for no match. Several typed words add up.
WHOLE, START, INSIDE, ONE_TYPO, TWO_TYPOS = range(5)


class MatchTest(base.BrowserTest):
    def setUp(self):
        super().setUp()
        self.open(fixture.PROJECTS[0])

    def score(self, query: str, *texts: str):
        return self.page.evaluate(
            "([query, texts]) => PS.match.score(query, texts)", [query, list(texts)]
        )

    def rank(self, query: str, items: list[dict]) -> list[str]:
        names = self.page.evaluate(
            "([query, items]) => PS.match.rank(query, items).map(x => x.name)",
            [query, items],
        )
        self.assertEqual(self.errors, [])
        return names

    def check_scores(self, cases):
        for query, text, want in cases:
            with self.subTest(query=query, text=text):
                self.assertEqual(self.score(query, text), want)

    def test_each_kind_of_match_has_its_own_score(self):
        self.check_scores(
            [
                ("python", "Python bindings", WHOLE),
                ("bindings", "Python bindings", WHOLE),
                ("pyt", "Python bindings", START),
                ("bind", "Python bindings", START),
                ("thon", "Python bindings", INSIDE),
                ("pythom", "Python bindings", ONE_TYPO),
                ("pithom", "Python bindings", TWO_TYPOS),
                ("shader", "Python bindings", None),
            ]
        )

    def test_typos_allowed_grow_with_the_typed_length(self):
        self.check_scores(
            [
                # 1 and 2 letters: none.
                ("x", "b", None),
                ("bx", "bo", None),
                ("bo", "bo", WHOLE),
                # 3 to 5 letters: one.
                ("kxm", "kim", ONE_TYPO),
                ("kxx", "kim", None),
                ("pxint", "paint", ONE_TYPO),
                ("pxxnt", "paint", None),
                # 6 letters and up: two.
                ("pxthxn", "python", TWO_TYPOS),
                ("pxxhxn", "python", None),
            ]
        )

    def test_one_typo_is_one_added_dropped_replaced_or_swapped_letter(self):
        self.check_scores(
            [
                ("jinniie", "jinnie", ONE_TYPO),
                ("jinie", "jinnie", ONE_TYPO),
                ("jinnia", "jinnie", ONE_TYPO),
                ("jinnei", "jinnie", ONE_TYPO),
                # Two drops are two typos, too many for four letters.
                ("pytn", "python", None),
            ]
        )

    def test_typos_add_up(self):
        self.check_scores(
            [
                ("jennei", "jinnie", TWO_TYPOS),
                ("jenney", "jinnie", None),
                # A dropped first letter counts too.
                ("inniex", "jinnie", TWO_TYPOS),
                # Not swaps: only one of the two letters moved.
                ("jinnxi", "jinnie", TWO_TYPOS),
                ("jinnex", "jinnie", TWO_TYPOS),
            ]
        )

    def test_length_difference_at_and_over_the_limit(self):
        self.check_scores(
            [
                ("paintxx", "paint", TWO_TYPOS),
                ("paintxxx", "paint", None),
                ("kimx", "kim", ONE_TYPO),
                ("kimxx", "kim", None),
            ]
        )

    def test_every_typed_word_must_match_in_any_order(self):
        self.check_scores(
            [
                ("jinnie kim", "Jinnie Kim", WHOLE),
                ("kim jinnie", "Jinnie Kim", WHOLE),
                ("jinie kim", "Jinnie Kim", ONE_TYPO),
                ("jinie kin", "Jinnie Kim", ONE_TYPO + ONE_TYPO),
                ("jin ki", "Jinnie Kim", START + START),
                ("jinnie smith", "Jinnie Kim", None),
            ]
        )

    def test_best_word_counts_when_several_match(self):
        # "pyth" is typo-close to "pith" and the start of "python".
        self.check_scores([("pyth", "pith python", START)])
        self.check_scores([("pyth", "python pith", START)])

    def test_any_of_several_texts_can_match(self):
        name, other = "Jinnie Kim", "Josephine Park"
        self.assertEqual(self.score("josephine", name, other), WHOLE)
        self.assertEqual(self.score("josephine jinnie", name, other), WHOLE)
        self.assertEqual(self.score("josephine jinnie", name), None)
        self.assertEqual(self.score("josephine jinnie", other), None)

    def test_case_accents_and_punctuation_are_ignored(self):
        self.check_scores(
            [
                ("JOSE", "José Núñez", WHOLE),
                ("núñez", "Jose Nunez", WHOLE),
                ("  jinnie,kim ", "Jinnie Kim", WHOLE),
                ("python3", "jinnie-python3", WHOLE),
            ]
        )

    def test_nothing_typed_matches_nothing(self):
        for query in ["", "   ", "-+"]:
            with self.subTest(query=query):
                self.assertEqual(self.score(query, "Jinnie Kim"), None)
                self.assertEqual(self.rank(query, [{"name": "Kim", "count": 1}]), [])
        self.assertEqual(self.rank("kim", [{"name": "Kim", "count": 1}]), ["Kim"])

    def test_rank_puts_better_matches_first_whatever_their_count(self):
        # Worst match first, with the largest count.
        items = [
            {"name": "smith", "count": 9},
            {"name": "pithom", "count": 8},
            {"name": "pythom", "count": 7},
            {"name": "xpython", "count": 6},
            {"name": "pythonic", "count": 5},
            {"name": "python", "count": 4},
        ]
        self.assertEqual(
            self.rank("python", items),
            ["python", "pythonic", "xpython", "pythom", "pithom"],
        )

    def test_rank_ties_go_to_the_larger_count_then_the_name(self):
        items = [
            {"name": "Ann B", "count": 2},
            {"name": "Ann C", "count": 10},
            {"name": "Ann A", "count": 2},
        ]
        want = ["Ann C", "Ann A", "Ann B"]
        self.assertEqual(self.rank("ann", items), want)
        self.assertEqual(self.rank("ann", items[::-1]), want)

    def test_rank_searches_aliases(self):
        items = [
            {"name": "Ann Lee", "aliases": ["annlee"], "count": 1},
            {"name": "Jinnie Kim", "aliases": ["Josephine Park"], "count": 1},
        ]
        self.assertEqual(self.rank("josephne", items), ["Jinnie Kim"])


if __name__ == "__main__":
    unittest.main()
