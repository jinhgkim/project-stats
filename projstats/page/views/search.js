// View: search. Typing suggests people and themes; the ones picked become
// chips in the box, and the PRs they match are listed below. Picks are kept in
// the URL by login (sperson) and theme name (stheme), joined with "|".

const SEARCH_LIST_LIMIT = 50;
const SUGGESTION_LIMIT = 8;
const THEME_SUGGESTION_LIMIT = 4;

// The people and themes picked, as indexes in the order picked. Anything in the
// URL that this project doesn't have is skipped.
PS.searchPicks = state => {
  const indexes = (text, names) => [...new Set((text || "").split("|").filter(Boolean)
    .map(x => names.indexOf(x)).filter(i => i >= 0))];
  return {
    people: indexes(state.sperson, PS.data.people.login),
    themes: indexes(state.stheme, PS.data.themes.name),
  };
};

// The state change that picks exactly these.
PS.searchPatch = ({people, themes}) => ({
  sperson: people.map(p => PS.data.people.login[p]).join("|") || undefined,
  stheme: themes.map(t => PS.data.themes.name[t]).join("|") || undefined,
});

// What can be picked for `query`, as [{label, options}] groups, the group with
// the better first match on top. Options have at least one PR in `counts`.
PS.searchSuggestions = (query, counts, picks) => {
  const {people, themes} = PS.data;
  const options = (group, label, aliases) => [...counts[group]]
    .filter(([id]) => !picks[group].includes(id))
    .map(([id, count]) => ({group, id, count, name: label(id), aliases: aliases(id)}));
  const ranked = (...args) => PS.match.rank(query, options(...args));
  const foundThemes = ranked("themes", t => themes.name[t], () => []).slice(0, THEME_SUGGESTION_LIMIT);
  const foundPeople = ranked("people", PS.personName, p => [people.login[p]])
    .slice(0, SUGGESTION_LIMIT - foundThemes.length);
  const best = group => PS.match.score(query, [group.options[0].name, ...group.options[0].aliases]);
  return [{label: "People", options: foundPeople}, {label: "Themes", options: foundThemes}]
    .filter(group => group.options.length)
    .sort((a, b) => best(a) - best(b));
};

PS.registerView({
  id: "search",
  title: "Search",
  tab: "search",
  order: 10,
  noTable: true,
  projectKeys: ["sperson", "stheme"],
  render(figure, ctx) {
    const {data, state, set} = ctx;
    const picks = PS.searchPicks(state);
    const rows = ctx.rowsExcept("theme", "people");
    const hasThemes = data.themes.name.length > 0;
    if (!figure.input) this.build(figure);
    figure.counts = PS.metrics.prCounts(rows, data);

    figure.subtitle.textContent = hasThemes ? "Find PRs by person or theme."
      : "Find PRs by person.";
    PS.fillHowto(figure, [
      "A PR is listed when someone opened it, or discussed it (a review or a comment), within the Dates and Activity filters.",
      hasThemes ? "Two people, or two themes: PRs matching either one. A person and a theme: PRs matching both."
        : "Two people: PRs matching either one.",
    ]);

    const unpick = (group, id) => {
      set(PS.searchPatch({...picks, [group]: picks[group].filter(x => x !== id)}));
      figure.input.focus();
    };
    const chip = (group, kind, id, name) => PS.el("span", {class: "chip"}, PS.el("span", {class: "kind"}, kind), name,
      PS.el("button", {type: "button", "aria-label": `Remove ${name}`, onclick: () => unpick(group, id)}, "×"));
    figure.chips.replaceChildren(
      ...picks.people.map(p => chip("people", "Person", p, PS.personName(p))),
      ...picks.themes.map(t => chip("themes", "Theme", t, data.themes.name[t])));

    const ignored = [
      PS.selectedThemes(state).length ? "Theme" : null,
      ...PS.leftOutLabels(state).map(label => `Include ${label}`),
    ].filter(Boolean);
    figure.ignored.hidden = !ignored.length;
    figure.ignored.textContent = `${ignored.join(" and ")} above ${ignored.length === 1 ? "doesn't" : "don't"} apply to the search.`;

    const some = picks.people.length > 0 || picks.themes.length > 0;
    figure.legend.hidden = !some;
    figure.toggle.hidden = true;
    if (!some) {
      figure.plot.replaceChildren();
      return;
    }

    const byPerson = picks.people.length > 0;
    const prs = PS.metrics.searchPrs(rows, data, picks);
    const num = n => n.toLocaleString("en-US");
    const did = [
      {name: "Code", key: "opened", color: GROUPS[0].color},
      {name: "Discussion", key: "discussed", color: GROUPS[1].color},
    ];
    figure.legend.replaceChildren(
      PS.el("span", {class: "total"}, `${num(prs.length)} ${prs.length === 1 ? "PR" : "PRs"}`),
      ...(byPerson ? did.filter(x => prs.some(p => p[x.key])).map(x => PS.el("span", {class: "key"},
        PS.charts.dot(x.color), `${x.name} ${num(prs.filter(p => p[x.key]).length)}`)) : []));
    if (!prs.length) {
      figure.plot.replaceChildren(PS.el("p", {class: "empty"}, "No PRs match the current filters."));
      return;
    }

    // Documents are in date order, so their index also orders PRs of one day.
    if (!figure.sort || (figure.sort.key === "activity" && !byPerson)) figure.sort = {key: "date", dir: "desc"};
    const author = p => (p.author === null ? "–" : PS.personName(p.author));
    const activity = p => (p.opened && p.discussed ? "Code, discussion" : p.opened ? "Code" : "Discussion");
    const text = {person: author, activity, item: p => data.docs.title[p.doc]}[figure.sort.key];
    const sign = figure.sort.dir === "asc" ? 1 : -1;
    prs.sort((a, b) => sign * (text ? text(a).localeCompare(text(b)) : a.doc - b.doc) || b.doc - a.doc);

    const id = `${state.sperson}|${state.stheme}`;
    if (figure.shownFor !== id) {
      figure.shownFor = id;
      figure.showAll = false;
    }
    figure.toggle.hidden = prs.length <= SEARCH_LIST_LIMIT;
    figure.toggle.textContent = figure.showAll ? "Show less" : `Show all ${num(prs.length)}`;
    figure.toggle.onclick = () => {
      figure.showAll = !figure.showAll;
      this.render(figure, ctx);
    };
    figure.plot.replaceChildren(PS.charts.listTable(figure.showAll ? prs : prs.slice(0, SEARCH_LIST_LIMIT), {
      sort: figure.sort,
      className: byPerson ? "data activity search with-activity" : "data activity search",
      onSort: key => {
        figure.sort = PS.nextSort(figure.sort, key);
        this.render(figure, ctx);
      },
      columns: [
        {key: "date", label: "Opened", order: "date", cell: p => PS.dayToText(data.docs.day[p.doc])},
        {key: "person", label: "Author", cell: author},
        byPerson ? {key: "activity", label: "Activity", cell: p => PS.el("span", {title: activity(p)},
          did.filter(x => p[x.key]).map(x => PS.charts.dot(x.color)), PS.el("span", {class: "sr-only"}, activity(p)))} : null,
        {key: "item", label: "PR", cell: p => PS.el("a", {href: PS.docUrl(p.doc)}, data.docs.title[p.doc])},
      ].filter(Boolean),
    }));
  },

  // The search box, made once so typing survives re-renders. The keyboard
  // follows the W3C combobox pattern: focus stays in the input, and
  // aria-activedescendant names the highlighted suggestion.
  build(figure) {
    const what = PS.data.themes.name.length ? "Search people and themes" : "Search people";
    const input = PS.el("input", {
      type: "text", role: "combobox", "aria-label": what, placeholder: what, "aria-autocomplete": "list",
      "aria-expanded": "false", "aria-controls": "search-list", autocomplete: "off", spellcheck: "false",
    });
    const list = PS.el("div", {class: "menu-list", id: "search-list", role: "listbox", "aria-label": "Suggestions", hidden: true});
    const box = PS.el("div", {class: "search-box"});
    figure.input = input;
    figure.chips = PS.el("span", {class: "search-chips"});
    figure.ignored = PS.el("p", {class: "search-note", hidden: true});
    figure.toggle = PS.el("button", {type: "button", hidden: true});
    box.append(figure.chips, input, list);
    figure.controls.append(box, figure.ignored);
    figure.root.querySelector(".head").append(figure.toggle);
    figure.legend.setAttribute("aria-live", "polite");

    let options = [];
    let active = -1;
    const mark = i => {
      active = i;
      options.forEach((o, j) => o.node.setAttribute("aria-selected", String(j === i)));
      if (i < 0) input.removeAttribute("aria-activedescendant");
      else {
        input.setAttribute("aria-activedescendant", options[i].node.id);
        options[i].node.scrollIntoView({block: "nearest"});
      }
    };
    const show = on => {
      list.hidden = !on;
      input.setAttribute("aria-expanded", String(on));
      if (!on) options = [];
      mark(-1);
    };
    const pick = ({group, id}) => {
      const picks = PS.searchPicks(PS.state);
      input.value = "";
      show(false);
      PS.set(PS.searchPatch({...picks, [group]: [...picks[group], id]}));
    };
    const optionNode = o => {
      const login = o.group === "people" && PS.data.people.login[o.id];
      o.node = PS.el("div", {class: "option", role: "option", id: `suggest-${o.group}-${o.id}`, "aria-selected": "false"},
        PS.el("span", {}, o.name, login && login !== o.name ? PS.el("span", {class: "login"}, login) : null),
        PS.el("span", {class: "count"}, `${o.count.toLocaleString("en-US")} ${o.count === 1 ? "PR" : "PRs"}`));
      // On mousedown, before the input loses focus and the list closes.
      o.node.addEventListener("mousedown", event => {
        event.preventDefault();
        pick(o);
      });
      return o.node;
    };
    const suggest = () => {
      if (!PS.match.words(input.value).length) return show(false);
      const groups = PS.searchSuggestions(input.value, figure.counts, PS.searchPicks(PS.state));
      show(true);
      options = groups.flatMap(g => g.options);
      list.replaceChildren(...groups.map(g => PS.el("div", {role: "group", "aria-label": g.label},
        PS.el("div", {class: "group-label", "aria-hidden": "true"}, g.label), g.options.map(optionNode))));
      if (!options.length) list.append(PS.el("div", {class: "none"}, "Nothing matches."));
    };
    input.oninput = suggest;
    input.addEventListener("blur", () => show(false));
    box.addEventListener("click", event => { if (event.target === box) input.focus(); });
    input.addEventListener("keydown", event => {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        if (list.hidden) suggest();
        if (!options.length) return;
        const n = options.length;
        mark(event.key === "ArrowDown" ? (active + 1) % n : (active <= 0 ? n : active) - 1);
      } else if (event.key === "Enter") {
        if (options.length) pick(options[Math.max(active, 0)]);
      } else if (event.key === "Escape") {
        show(false);
      } else if (event.key === "Backspace" && !input.value) {
        const picks = PS.searchPicks(PS.state);
        const group = picks.themes.length ? "themes" : "people";
        if (picks[group].length) PS.set(PS.searchPatch({...picks, [group]: picks[group].slice(0, -1)}));
      }
    });
  },
});
