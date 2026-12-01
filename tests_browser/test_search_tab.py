import unittest

from tests_browser import base, fixture

# Everything here is worked out by hand from fixture.fill_search.
JIN = "Jinnie Kim"
JIN_ROWS = [
    ["2020-02-10", "Ann Lee", "Discussion", "Manual"],
    ["2020-01-10", JIN, "Code", "Zip bindings"],
]


class SearchTabTest(base.BrowserTest):
    def setUp(self):
        super().setUp()
        self.input = self.page.locator("#view-search input")
        self.list = self.page.locator("#search-list")
        self.toggle = self.page.locator("#view-search .head button")

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open_search(self, hash: str = "", name: str = fixture.SEARCH):
        self.open(name, f"#tab=search{hash}")
        # Changing only the hash does not reload the page.
        self.page.reload()
        self.page.wait_for_selector("#tabs .tab")

    def suggestions(self, query: str) -> list[str]:
        """Each group's label and options, in order."""
        self.input.fill(query)
        return self.shown()

    def shown(self) -> list[str]:
        return self.list.locator(".group-label, .option, .none").evaluate_all(
            "ns => ns.filter(n => n.offsetParent).map(n => [...n.childNodes].map(c => c.textContent).join(' | '))"
        )

    def highlighted(self) -> list[str]:
        """The highlighted option's name, checked against what the input points at."""
        names = self.list.locator('.option[aria-selected="true"]').evaluate_all(
            "ns => ns.map(n => [n.id, n.firstChild.firstChild.textContent])"
        )
        pointed = self.input.get_attribute("aria-activedescendant")
        self.assertEqual([id for id, _ in names], [pointed] if pointed else [])
        return [name for _, name in names]

    def pick(self, query: str):
        self.input.fill(query)
        self.page.keyboard.press("Enter")

    def chips(self) -> list[str]:
        return self.page.locator("#view-search .chip").evaluate_all(
            "cs => cs.map(c => `${c.childNodes[0].textContent}: ${c.childNodes[1].textContent}`)"
        )

    def rows(self) -> list[list[str]]:
        return self.page.locator("#view-search table tbody tr").evaluate_all(
            "rs => rs.map(r => [...r.cells].map(c => c.textContent))"
        )

    def headers(self) -> list[str]:
        return self.page.locator("#view-search thead button").evaluate_all(
            "bs => bs.map(b => b.firstChild.textContent)"
        )

    def titles(self) -> list[str]:
        return [row[-1] for row in self.rows()]

    def legend(self) -> list[str]:
        return (
            self.page.locator("#view-search .legend")
            .first.locator("span.total, span.key")
            .all_inner_texts()
        )

    def empty(self) -> str:
        return self.page.locator("#view-search .empty").inner_text()

    def plot_text(self) -> str:
        return self.page.locator("#view-search .plot").inner_text()

    def focused(self) -> bool:
        return self.input.evaluate("n => document.activeElement === n")

    def sort_by(self, label: str):
        self.page.locator("#view-search thead button", has_text=label).click()


class SuggestionsTest(SearchTabTest):
    def test_name_login_theme_and_typo(self):
        self.open_search()
        cases = [
            ("jinie", ["People", f"{JIN}jkx | 2 PRs"]),
            ("jkx", ["People", f"{JIN}jkx | 2 PRs"]),
            ("cy", ["People", "Cy Youngcy | 1 PR"]),
            ("solo", ["People", "solo | 1 PR"]),
            ("pyt", ["Themes", "Python bindings | 2 PRs"]),
            ("jenney", ["Nothing matches."]),
        ]
        for query, want in cases:
            with self.subTest(query=query):
                self.assertEqual(self.suggestions(query), want)

    def test_people_and_themes_without_prs_are_not_suggested(self):
        self.open_search()
        names = self.page.evaluate(
            "[PS.data.people.name, PS.data.themes.name].map(n => n.join())"
        )
        self.assertIn("Jinnie Issue", names[0])
        self.assertIn("Jinnie Commit", names[0])
        self.assertIn("Unused", names[1])
        self.assertEqual(self.suggestions("jinnie"), ["People", f"{JIN}jkx | 2 PRs"])
        self.assertEqual(self.suggestions("unused"), ["Nothing matches."])

    def test_at_most_four_themes_and_eight_in_all(self):
        self.open_search()
        self.assertEqual(
            self.suggestions("topic"),
            ["People"]
            + [f"Topic Person{n}t{n}x | 1 PR" for n in range(4)]
            + ["Themes"]
            + [f"Topic {n} | 1 PR" for n in range(4)],
        )
        self.assertEqual(
            self.suggestions("person"),
            ["People"] + [f"Topic Person{n}t{n}x | 1 PR" for n in range(8)],
        )

    def test_group_with_the_better_match_comes_first(self):
        self.open_search()
        self.assertEqual(
            self.suggestions("topic 1"),
            ["Themes", "Topic 1 | 1 PR", "People", "Topic Person1t1x | 1 PR"],
        )

    def test_picked_ones_are_not_suggested_again(self):
        self.open_search("&sperson=jkx&stheme=Python bindings")
        self.assertEqual(self.suggestions("jinnie"), ["Nothing matches."])
        self.assertEqual(self.suggestions("pyt"), ["Nothing matches."])
        self.assertEqual(self.suggestions("doc"), ["Themes", "Documentation | 2 PRs"])

    def test_counts_follow_the_activity_and_date_filters(self):
        cases = [
            ("&kinds=commit,pr", "jkx", ["People", f"{JIN}jkx | 1 PR"]),
            ("&kinds=commit,pr", "cy", ["Nothing matches."]),
            ("&kinds=review,issue,comment", "cy", ["People", "Cy Youngcy | 1 PR"]),
            (
                "&from=2020-02-11&to=2020-02-11",
                "doc",
                ["Themes", "Documentation | 1 PR"],
            ),
            ("&from=2020-02-12&to=2020-02-12", "doc", ["Nothing matches."]),
        ]
        for hash, query, want in cases:
            with self.subTest(hash=hash, query=query):
                self.open_search(hash)
                self.assertEqual(self.suggestions(query), want)

    def test_list_is_closed_until_something_is_typed(self):
        self.open_search()
        self.input.click()
        self.assertFalse(self.list.is_visible())
        self.assertEqual(self.input.get_attribute("aria-expanded"), "false")
        self.input.fill("jin")
        self.assertTrue(self.list.is_visible())
        self.assertEqual(self.input.get_attribute("aria-expanded"), "true")
        self.input.fill("  ")
        self.assertFalse(self.list.is_visible())


class PickingTest(SearchTabTest):
    def test_enter_takes_the_first_suggestion_and_clears_the_box(self):
        self.open_search()
        self.pick("jinie")
        self.assertEqual(self.chips(), [f"Person: {JIN}"])
        self.assertEqual(self.input.input_value(), "")
        self.assertTrue(self.focused())
        self.assertFalse(self.list.is_visible())
        self.assertEqual(self.hash_of()["sperson"], ["jkx"])
        self.assertEqual(self.rows(), JIN_ROWS)
        self.pick("doc")
        self.assertEqual(self.chips(), [f"Person: {JIN}", "Theme: Documentation"])
        self.assertEqual(self.hash_of()["stheme"], ["Documentation"])
        self.assertEqual(self.rows(), JIN_ROWS[:1])

    def test_arrows_move_the_highlight_around_and_enter_takes_it(self):
        self.open_search()
        self.input.fill("topic 1")
        self.assertEqual(self.highlighted(), [])
        for key, want in [
            ("ArrowDown", "Topic 1"),
            ("ArrowDown", "Topic Person1"),
            ("ArrowDown", "Topic 1"),
            ("ArrowUp", "Topic Person1"),
            ("ArrowUp", "Topic 1"),
            ("ArrowDown", "Topic Person1"),
        ]:
            self.page.keyboard.press(key)
            self.assertEqual(self.highlighted(), [want])
        self.page.keyboard.press("Enter")
        self.assertEqual(self.chips(), ["Person: Topic Person1"])

    def test_arrow_up_starts_at_the_last_suggestion(self):
        self.open_search()
        self.input.fill("topic 1")
        self.page.keyboard.press("ArrowUp")
        self.assertEqual(self.highlighted(), ["Topic Person1"])

    def test_highlighted_suggestion_scrolls_into_view(self):
        self.page.set_viewport_size({"width": 1280, "height": 450})
        self.open_search()
        self.input.fill("topic")
        last = self.list.locator(".option").last
        self.assertGreater(last.bounding_box()["y"], 450)
        self.page.keyboard.press("ArrowUp")
        self.assertEqual(self.highlighted(), ["Topic 3"])
        box = last.bounding_box()
        self.assertLessEqual(box["y"] + box["height"], 450)

    def test_arrows_leave_the_cursor_where_it_is(self):
        self.open_search()
        self.input.fill("topic 1")
        for key in ("ArrowUp", "ArrowDown"):
            self.page.keyboard.press(key)
            self.assertEqual(self.input.evaluate("n => n.selectionStart"), 7)

    def test_arrows_do_nothing_when_nothing_matches(self):
        self.open_search()
        self.assertEqual(self.suggestions("jenney"), ["Nothing matches."])
        for key in ("ArrowDown", "ArrowUp"):
            self.page.keyboard.press(key)
            self.assertEqual(self.highlighted(), [])
        self.assertEqual(self.errors, [])

    def test_typing_more_drops_the_highlight(self):
        self.open_search()
        self.input.fill("topic 1")
        self.page.keyboard.press("ArrowDown")
        self.assertEqual(self.highlighted(), ["Topic 1"])
        self.input.fill("topic")
        self.assertEqual(self.highlighted(), [])

    def test_escape_closes_the_list_and_arrow_down_reopens_it(self):
        self.open_search()
        self.input.fill("jin")
        self.page.keyboard.press("Escape")
        self.assertFalse(self.list.is_visible())
        self.assertEqual(self.input.input_value(), "jin")
        self.page.keyboard.press("Enter")
        self.assertEqual(self.chips(), [])
        self.page.keyboard.press("ArrowDown")
        self.assertTrue(self.list.is_visible())
        self.assertEqual(self.highlighted(), [JIN])

    def test_clicking_a_suggestion_takes_it(self):
        self.open_search()
        self.input.fill("topic 1")
        self.list.locator(".option", has_text="Topic Person1").click()
        self.assertEqual(self.chips(), ["Person: Topic Person1"])
        self.assertTrue(self.focused())

    def test_clicking_the_edge_of_the_box_focuses_the_input(self):
        self.open_search()
        self.assertFalse(self.focused())
        self.page.locator("#view-search .search-box").click(position={"x": 3, "y": 3})
        self.assertTrue(self.focused())

    def test_leaving_the_box_closes_the_list(self):
        self.open_search()
        self.input.fill("jin")
        self.page.click("#view-search h3")
        self.assertFalse(self.list.is_visible())

    def test_enter_takes_nothing_when_nothing_matches(self):
        self.open_search()
        self.pick("jenney")
        self.assertEqual(self.chips(), [])
        self.assertEqual(self.input.input_value(), "jenney")

    def test_backspace_in_an_empty_box_removes_the_last_chip(self):
        self.open_search("&sperson=jkx|ann&stheme=Documentation")
        self.input.fill("x")
        self.page.keyboard.press("Backspace")
        self.assertEqual(len(self.chips()), 3)
        for want in [[f"Person: {JIN}", "Person: Ann Lee"], [f"Person: {JIN}"], [], []]:
            self.page.keyboard.press("Backspace")
            self.assertEqual(self.chips(), want)
        self.assertEqual(self.hash_of(), {"tab": ["search"], "period": ["quarter"]})

    def test_chip_button_removes_only_its_chip(self):
        self.open_search("&sperson=jkx|ann&stheme=Documentation")
        self.page.click(f'#view-search [aria-label="Remove {JIN}"]')
        self.assertEqual(self.chips(), ["Person: Ann Lee", "Theme: Documentation"])
        self.assertTrue(self.focused())
        self.page.click('#view-search [aria-label="Remove Documentation"]')
        self.assertEqual(self.chips(), ["Person: Ann Lee"])


class ResultsTest(SearchTabTest):
    def test_person_shows_what_they_did(self):
        self.open_search("&sperson=jkx")
        self.assertEqual(self.headers(), ["Opened", "Author", "Activity", "PR"])
        self.assertEqual(self.rows(), JIN_ROWS)
        self.assertEqual(self.legend(), ["2 PRs", "Code 1", "Discussion 1"])
        self.assertEqual(
            self.page.locator("#view-search tbody a").evaluate_all(
                "as => as.map(a => a.href)"
            ),
            [f"https://github.com/org/{fixture.SEARCH}/pull/{n}" for n in (2, 1)],
        )

    def test_activity_is_dots_with_hidden_words(self):
        code, talk = "var(--kind-code)", "var(--kind-discussion)"
        for person, want in [
            ("jkx", [["Discussion", talk], ["Code", code]]),
            (
                "jkx|ann",
                [
                    ["Code", code],
                    ["Code, discussion", code, talk],
                    ["Code, discussion", code, talk],
                ],
            ),
        ]:
            self.open_search(f"&sperson={person}")
            cells = self.page.locator("#view-search tbody td:nth-child(3)")
            self.assertEqual(
                cells.evaluate_all(
                    """cs => cs.map(c => [c.firstChild.title,
                      ...[...c.querySelectorAll(".status")].map(s => s.style.background)])"""
                ),
                want,
            )
            words = cells.locator(".sr-only")
            self.assertEqual(words.all_text_contents(), [w[0] for w in want])
            # Nothing but the hidden words is text, and they take no room.
            self.assertEqual(
                cells.evaluate_all("cs => cs.map(c => c.textContent)"),
                words.all_text_contents(),
            )
            for k in range(words.count()):
                self.assertLessEqual(words.nth(k).bounding_box()["width"], 1)
            # No gap: the first dot is at the left edge in every row.
            lefts = cells.evaluate_all(
                "cs => cs.map(c => c.querySelector('.status').getBoundingClientRect().left)"
            )
            self.assertEqual(lefts, [lefts[0]] * len(want))
        self.assertEqual(self.legend(), ["3 PRs", "Code 3", "Discussion 2"])

    def test_theme_alone_has_no_activity_column(self):
        self.open_search("&stheme=Documentation")
        self.assertEqual(self.headers(), ["Opened", "Author", "PR"])
        # Both opened the same day, the later one first.
        self.assertEqual(
            self.rows(),
            [
                ["2020-02-10", "Ann Lee", "Alpha docs"],
                ["2020-02-10", "Ann Lee", "Manual"],
            ],
        )
        self.assertEqual(self.legend(), ["2 PRs"])

    def test_unknown_author_and_a_single_pr(self):
        self.open_search("&stheme=Automation")
        self.assertEqual(self.rows(), [["2020-03-10", "–", "Bot update"]])
        self.assertEqual(self.legend(), ["1 PR"])

    def test_nothing_picked_and_nothing_found(self):
        self.open_search()
        self.assertEqual(self.plot_text(), "")
        self.assertEqual(self.legend(), [])
        self.assertFalse(self.toggle.is_visible())
        self.open_search("&sperson=cy&stheme=Documentation")
        self.assertEqual(self.empty(), "No PRs match the current filters.")
        self.assertEqual(self.legend(), ["0 PRs"])

    def test_removing_the_last_chip_clears_the_list(self):
        self.open_search("&sperson=more")
        legend = self.page.locator("#view-search .legend").first
        self.assertTrue(self.toggle.is_visible())
        self.assertTrue(legend.is_visible())
        self.page.click('#view-search [aria-label="Remove Fiftyone Prs"]')
        self.assertEqual(self.plot_text(), "")
        self.assertEqual(self.rows(), [])
        self.assertFalse(self.toggle.is_visible())
        self.assertFalse(legend.is_visible())

    def test_activity_and_date_filters_narrow_the_list(self):
        self.open_search("&sperson=jkx")
        for choice, want in [
            ("Code", ["Zip bindings"]),
            ("Discussion", ["Manual"]),
            ("All", ["Manual", "Zip bindings"]),
        ]:
            self.page.click(f"#filter-kind button[data-label={choice}]")
            self.assertEqual(self.titles(), want)
        for day, want in [
            ("2020-02-10", []),
            ("2020-02-11", ["Manual"]),
            ("2020-02-12", []),
        ]:
            self.open_search(f"&sperson=jkx&from={day}&to={day}")
            self.assertEqual(self.titles(), want)

    def test_theme_and_left_out_filters_do_not_apply_and_a_line_says_so(self):
        note = self.page.locator("#view-search .search-note")
        for hash, want in [
            ("", None),
            ("&theme=Automation", "Theme above doesn't apply to the search."),
            ("&without=ann", "Include maintainer above doesn't apply to the search."),
            (
                "&theme=Automation&without=ann",
                "Theme and Include maintainer above don't apply to the search.",
            ),
        ]:
            with self.subTest(hash=hash):
                self.open_search(f"&sperson=ann{hash}")
                self.assertEqual(
                    self.titles(), ["Alpha docs", "Manual", "Zip bindings"]
                )
                self.assertEqual(note.is_visible(), want is not None)
                if want:
                    self.assertEqual(note.inner_text(), want)
                self.assertEqual(
                    self.suggestions("pyt"), ["Themes", "Python bindings | 2 PRs"]
                )

    def test_each_column_sorts_both_ways(self):
        self.open_search("&sperson=jkx|ann")
        alpha, manual, zipped = "Alpha docs", "Manual", "Zip bindings"
        self.assertEqual(self.titles(), [alpha, manual, zipped])
        for label, want in [
            ("Opened", [zipped, manual, alpha]),
            ("PR", [alpha, manual, zipped]),
            ("PR", [zipped, manual, alpha]),
            # Ties go newest first in both directions.
            ("Author", [alpha, manual, zipped]),
            ("Author", [zipped, alpha, manual]),
            ("Activity", [alpha, manual, zipped]),
            ("Activity", [manual, zipped, alpha]),
            ("Opened", [alpha, manual, zipped]),
        ]:
            self.sort_by(label)
            self.assertEqual(self.titles(), want, label)

    def test_sort_by_activity_ends_when_the_column_goes(self):
        self.open_search("&sperson=jkx|ann&stheme=Python bindings")
        self.sort_by("PR")
        self.sort_by("Activity")
        for name in [JIN, "Ann Lee"]:
            self.page.click(f'#view-search [aria-label="Remove {name}"]')
        self.assertEqual(self.titles(), ["Manual", "Zip bindings"])
        self.assertEqual(
            self.page.locator("#view-search th").first.get_attribute("aria-sort"),
            "descending",
        )

    def test_show_all_appears_only_past_fifty(self):
        self.open_search("&sperson=fifty")
        self.assertEqual(len(self.rows()), 50)
        self.assertFalse(self.toggle.is_visible())
        self.open_search("&sperson=more")
        self.assertEqual(len(self.rows()), 50)
        self.assertEqual(self.toggle.inner_text(), "Show all 51")
        self.toggle.click()
        self.assertEqual(len(self.rows()), 51)
        self.assertEqual(self.toggle.inner_text(), "Show less")
        self.toggle.click()
        self.assertEqual(len(self.rows()), 50)

    def test_the_box_stays_put_when_show_all_appears(self):
        self.open_search("&sperson=fifty")
        self.assertFalse(self.toggle.is_visible())
        before = self.page.locator("#view-search .search-box").bounding_box()
        self.open_search("&sperson=more")
        self.assertTrue(self.toggle.is_visible())
        after = self.page.locator("#view-search .search-box").bounding_box()
        self.assertEqual(after["y"], before["y"])

    def test_a_new_search_starts_short_again(self):
        self.open_search("&sperson=more")
        self.toggle.click()
        self.assertEqual(len(self.rows()), 51)
        self.pick("fifty prs")
        self.assertEqual(self.legend()[0], "101 PRs")
        self.assertEqual(len(self.rows()), 50)
        self.assertEqual(self.toggle.inner_text(), "Show all 101")


class UrlTest(SearchTabTest):
    def test_picks_survive_a_reload(self):
        self.open_search()
        self.pick("jkx")
        self.pick("ann")
        self.pick("python")
        self.page.reload()
        self.page.wait_for_selector("#tabs .tab")
        self.assertEqual(
            self.chips(),
            [f"Person: {JIN}", "Person: Ann Lee", "Theme: Python bindings"],
        )
        self.assertEqual(self.titles(), ["Manual", "Zip bindings"])

    def test_unknown_empty_and_repeated_names_are_skipped(self):
        self.open_search("&sperson=nobody|jkx|jkx||&stheme=Gone")
        self.assertEqual(self.chips(), [f"Person: {JIN}"])
        self.assertEqual(self.rows(), JIN_ROWS)

    def test_switching_projects_drops_the_picks(self):
        first, second = fixture.PROJECTS
        self.open_search("&sperson=ann", first)
        self.assertEqual(self.chips(), ["Person: Ann Lee"])
        self.page.select_option("#project", label=second)
        self.page.wait_for_url(f"**/org__{second}.html**")
        self.page.wait_for_selector("#tabs .tab")
        self.assertEqual(self.hash_of()["tab"], ["search"])
        self.assertNotIn("sperson", self.hash_of())
        self.assertEqual(self.chips(), [])


class PageTest(SearchTabTest):
    def test_search_is_the_last_tab(self):
        self.open_search()
        tabs = self.page.locator("#tabs .tab").all_inner_texts()
        self.assertEqual(
            tabs, ["Overview", "People", "Themes (experimental)", "Search"]
        )

    def test_project_without_themes_searches_people_only(self):
        self.open_search(name=fixture.PROJECTS[0])
        self.assertEqual(self.input.get_attribute("placeholder"), "Search people")
        self.pick("ann")
        self.assertEqual(self.chips(), ["Person: Ann Lee"])
        self.assertEqual(len(self.rows()), 1)
        self.open_search()
        self.assertEqual(
            self.input.get_attribute("placeholder"), "Search people and themes"
        )

    def test_phone_widths_do_not_overflow_the_page(self):
        for width in (360, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 800})
                self.open_search("&sperson=jkx|ann&stheme=Documentation")
                self.assertEqual(len(self.rows()), 2)
                extra = self.page.evaluate(
                    "document.documentElement.scrollWidth - innerWidth"
                )
                self.assertLessEqual(extra, 0)
                column = self.page.locator("#view-search th").last.bounding_box()
                self.assertGreaterEqual(column["width"], 300)

    def test_open_tab_scrolls_into_view_when_the_tabs_do_not_fit(self):
        # Too narrow for the four tabs, whatever fonts are installed.
        self.page.set_viewport_size({"width": 280, "height": 800})
        self.open_search()
        tabs = self.page.locator("#tabs")
        self.assertTrue(tabs.evaluate("t => t.scrollWidth > t.clientWidth"))

        def in_view(id: str) -> bool:
            # A pixel of slack for rounding.
            return tabs.evaluate(
                """(t, id) => {
                  const row = t.getBoundingClientRect();
                  const tab = document.getElementById(id).getBoundingClientRect();
                  return tab.left >= row.left - 1 && tab.right <= row.right + 1;
                }""",
                id,
            )

        self.assertTrue(in_view("tab-search"))
        self.assertFalse(in_view("tab-overview"))
        self.page.evaluate("PS.openTab('overview')")
        self.assertTrue(in_view("tab-overview"))
        self.assertFalse(in_view("tab-search"))
        # A redraw without a tab change leaves the row where it was scrolled to.
        tabs.evaluate("t => { t.scrollLeft = t.scrollWidth; }")
        self.page.evaluate("PS.set({period: 'year'})")
        self.assertTrue(in_view("tab-search"))


if __name__ == "__main__":
    unittest.main()
