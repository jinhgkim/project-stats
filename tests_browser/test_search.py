import unittest

from tests_browser import base, fixture

KINDS = ["commit", "pr", "review", "issue", "comment"]
JIN, ANN, CY, DEE = range(4)
DOC_SOURCES = ["pr", "pr", "pr", "issue", "commit", "pr"]
OPENED_BY_JIN, OPENED_BY_ANN, COMMIT_ONLY, ISSUE, COMMIT, BY_BOT = range(6)
PYTHON, DOCS, ISSUES, BUILD = range(4)
# (person, kind, document); -1 is activity without a document.
ROWS = [
    (JIN, "pr", OPENED_BY_JIN),
    (ANN, "review", OPENED_BY_JIN),
    (ANN, "pr", OPENED_BY_ANN),
    (JIN, "comment", OPENED_BY_ANN),
    (JIN, "commit", COMMIT_ONLY),
    (DEE, "commit", COMMIT_ONLY),
    (JIN, "issue", ISSUE),
    (ANN, "comment", ISSUE),
    (JIN, "commit", COMMIT),
    (CY, "comment", BY_BOT),
    (CY, "review", BY_BOT),
    (CY, "comment", BY_BOT),
    (JIN, "comment", -1),
]
# (document, theme)
THEMES = [
    (OPENED_BY_JIN, PYTHON),
    (OPENED_BY_ANN, PYTHON),
    (OPENED_BY_ANN, DOCS),
    (COMMIT_ONLY, DOCS),
    (ISSUE, ISSUES),
    (BY_BOT, BUILD),
]
DATA = {
    "kinds": KINDS,
    "docs": {"source": DOC_SOURCES},
    "activity": {
        "person": [p for p, _, _ in ROWS],
        "kind": [KINDS.index(k) for _, k, _ in ROWS],
        "doc": [d for _, _, d in ROWS],
    },
    "themes": {"doc": [d for d, _ in THEMES], "theme": [t for _, t in THEMES]},
}
CODE = ["commit", "pr"]
DISCUSSION = ["review", "issue", "comment"]


def rows(kinds=KINDS) -> list[int]:
    return [i for i, (_, kind, _) in enumerate(ROWS) if kind in kinds]


def found(doc: int, author: int | None, did: str) -> dict:
    return {
        "doc": doc,
        "author": author,
        "opened": "opened" in did.split(),
        "discussed": "discussed" in did.split(),
    }


class SearchPrsTest(base.BrowserTest):
    def setUp(self):
        super().setUp()
        self.open(fixture.PROJECTS[0])

    def search(self, kinds=KINDS, **picks) -> list[dict]:
        return self.page.evaluate(
            "([rows, data, picks]) => PS.metrics.searchPrs(rows, data, picks)",
            [rows(kinds), DATA, picks],
        )

    def counts(self, kinds=KINDS) -> dict:
        return self.page.evaluate(
            """([rows, data]) => {
              const {people, themes} = PS.metrics.prCounts(rows, data);
              return {people: [...people].sort(), themes: [...themes].sort()};
            }""",
            [rows(kinds), DATA],
        )

    def test_person_finds_prs_they_opened_or_discussed(self):
        self.assertEqual(
            self.search(people=[JIN]),
            [
                found(OPENED_BY_JIN, JIN, "opened"),
                found(OPENED_BY_ANN, ANN, "discussed"),
            ],
        )

    def test_review_counts_as_discussed(self):
        self.assertEqual(
            self.search(["review"], people=[ANN]),
            [found(OPENED_BY_JIN, JIN, "discussed")],
        )

    def test_commits_and_issues_find_nothing(self):
        self.assertEqual(self.search(["commit", "issue"], people=[JIN]), [])
        self.assertEqual(self.search(people=[DEE]), [])
        self.assertEqual(self.search(themes=[ISSUES]), [])

    def test_theme_finds_its_prs_and_what_anyone_did(self):
        self.assertEqual(
            self.search(themes=[PYTHON]),
            [
                found(OPENED_BY_JIN, JIN, "opened discussed"),
                found(OPENED_BY_ANN, ANN, "opened discussed"),
            ],
        )
        # The other Docs PR has only commits.
        self.assertEqual(
            self.search(themes=[DOCS]),
            [found(OPENED_BY_ANN, ANN, "opened discussed")],
        )

    def test_person_and_theme_must_both_match(self):
        self.assertEqual(
            self.search(people=[JIN], themes=[DOCS]),
            [found(OPENED_BY_ANN, ANN, "discussed")],
        )
        self.assertEqual(self.search(people=[CY], themes=[DOCS]), [])

    def test_either_of_two_people(self):
        self.assertEqual(
            self.search(people=[JIN, CY]),
            [
                found(OPENED_BY_JIN, JIN, "opened"),
                found(OPENED_BY_ANN, ANN, "discussed"),
                found(BY_BOT, None, "discussed"),
            ],
        )

    def test_either_of_two_themes(self):
        self.assertEqual(
            self.search(themes=[DOCS, BUILD]),
            [
                found(OPENED_BY_ANN, ANN, "opened discussed"),
                found(BY_BOT, None, "discussed"),
            ],
        )

    def test_two_people_and_a_theme(self):
        self.assertEqual(
            self.search(people=[JIN, ANN], themes=[PYTHON]),
            [
                found(OPENED_BY_JIN, JIN, "opened discussed"),
                found(OPENED_BY_ANN, ANN, "opened discussed"),
            ],
        )

    def test_several_rows_on_a_pr_give_one_result_without_a_known_author(self):
        self.assertEqual(self.search(people=[CY]), [found(BY_BOT, None, "discussed")])

    def test_only_the_given_rows_count_but_the_author_is_always_known(self):
        self.assertEqual(
            self.search(CODE, people=[JIN]), [found(OPENED_BY_JIN, JIN, "opened")]
        )
        self.assertEqual(
            self.search(DISCUSSION, people=[JIN]),
            [found(OPENED_BY_ANN, ANN, "discussed")],
        )
        self.assertEqual(
            self.search(CODE, themes=[PYTHON]),
            [
                found(OPENED_BY_JIN, JIN, "opened"),
                found(OPENED_BY_ANN, ANN, "opened"),
            ],
        )

    def test_nothing_picked_finds_nothing(self):
        self.assertEqual(self.search(), [])
        self.assertEqual(self.search(people=[], themes=[]), [])

    def test_pr_counts_skip_people_and_themes_without_prs(self):
        self.assertEqual(
            self.counts(),
            {
                "people": [[JIN, 2], [ANN, 2], [CY, 1]],
                "themes": [[PYTHON, 2], [DOCS, 1], [BUILD, 1]],
            },
        )

    def test_pr_counts_follow_the_rows(self):
        self.assertEqual(
            self.counts(CODE),
            {"people": [[JIN, 1], [ANN, 1]], "themes": [[PYTHON, 2], [DOCS, 1]]},
        )


class RowsExceptTest(base.BrowserTest):
    def ctx(self, hash: str, expression: str, arg=None):
        """The value of `expression` (a function of a view's ctx and `arg`)."""
        self.load(hash)
        value = self.page.evaluate(
            f"""arg => {{
              let out;
              PS.registerView({{id: "probe", render(figure, ctx) {{ out = ({expression})(ctx, arg); }}}});
              PS.set({{}});
              return out;
            }}""",
            arg,
        )
        self.assertEqual(self.errors, [])
        return value

    def kept(self, *ids: str) -> list[str]:
        return self.ctx(
            "#from=2020-05-02&kinds=commit,pr",
            """(ctx, ids) => ctx.rowsExcept(...ids).map(i =>
              `${PS.dayToText(ctx.data.activity.day[i])} ${ctx.data.kinds[ctx.data.activity.kind[i]]}`)""",
            list(ids),
        )

    def test_skips_every_named_filter(self):
        in_both = ["2020-06-05 commit", "2021-03-05 commit"]
        any_date = ["2019-03-05 commit", "2020-03-05 commit", "2020-05-01 pr"]
        any_kind = ["2020-05-02 review", "2020-07-01 issue", "2020-07-02 comment"]
        any_kind.append("2021-08-01 issue")
        self.assertEqual(sorted(self.kept()), in_both)
        self.assertEqual(sorted(self.kept("dates")), sorted(in_both + any_date))
        self.assertEqual(sorted(self.kept("kind")), sorted(in_both + any_kind))
        everything = sorted(in_both + any_date + any_kind)
        self.assertEqual(sorted(self.kept("dates", "kind")), everything)
        self.assertEqual(sorted(self.kept("kind", "dates")), everything)
        self.assertEqual(sorted(self.kept("theme", "people")), in_both)

    def test_calls_in_one_render_do_not_share_results(self):
        counts = self.ctx(
            "#from=2020-05-02&kinds=commit,pr",
            """ctx => [["dates"], ["kind"], ["dates", "kind"], ["kind", "dates"], []]
              .map(ids => ctx.rowsExcept(...ids).length)""",
        )
        self.assertEqual(counts, [5, 6, 9, 9, 2])

    def test_search_follows_both_ends_of_the_date_range(self):
        # Bo opened the PR on 2020-05-01; Ann reviewed it the day after.
        cases = [
            ("2020-04-30", "2020-04-30", []),
            ("2020-05-01", "2020-05-01", ["Bo Ray opened"]),
            ("2020-05-02", "2020-05-02", ["Ann Lee discussed"]),
            ("2020-05-01", "2020-05-02", ["Bo Ray opened", "Ann Lee discussed"]),
            ("2020-05-03", "2020-05-03", []),
        ]
        for start, end, want in cases:
            with self.subTest(start=start, end=end):
                got = self.ctx(
                    f"#from={start}&to={end}",
                    """ctx => ["Bo Ray", "Ann Lee"].flatMap(name => {
                      const person = ctx.data.people.name.indexOf(name);
                      return PS.metrics.searchPrs(ctx.rowsExcept("theme", "people"), ctx.data, {people: [person]})
                        .map(x => `${name}${x.opened ? " opened" : ""}${x.discussed ? " discussed" : ""}`);
                    })""",
                )
                self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
