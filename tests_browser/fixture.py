"""A small two-project site, plus one unlisted project, built the way the daily
deploy builds it and served on localhost, for the browser tests."""

import contextlib
import functools
import http.server
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path

from projstats import config, deploy, export, page, storage
from tests.github_rows import (
    add_commit,
    add_commit_login,
    add_event,
    add_github_user,
    add_item,
)

# Listed out of alphabetical order, so the switcher order is the list order.
PROJECTS = ["zulu", "alpha"]
UNLISTED = "ghost"
# A page with themes for the search tests, in the site but not in the switcher.
SEARCH = "search"


def ts(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=UTC).timestamp())


def fill(conn, extra: bool) -> None:
    for sha, when, name, login in [
        ("a1", "2019-03-05T10:00", "Ann Lee", "ann"),
        ("a2", "2020-03-05T10:00", "Ann Lee", "ann"),
        ("a3", "2021-03-05T10:00", "Ann Lee", "ann"),
        ("b1", "2020-06-05T10:00", "Bo Ray", "bo"),
    ]:
        email = f"{login}@x.example"
        add_commit(conn, sha, ts(when), name, email)
        add_commit_login(conn, sha, email, login)
    add_item(conn, "P1", 1, "pr", "bo", ts("2020-05-01T00:00"))
    add_item(conn, "I2", 2, "issue", "cy", ts("2020-07-01T00:00"))
    add_event(conn, "R1", "P1", "review", "ann", ts("2020-05-02T00:00"))
    add_event(conn, "C1", "I2", "comment", "bo", ts("2020-07-02T00:00"))
    if extra:
        add_item(conn, "I3", 3, "issue", "dee", ts("2021-08-01T00:00"))
    conn.commit()


def fill_search(conn) -> None:
    """PRs 1 to 4 are written out; the rest are enough people, themes, and PRs
    to reach the search's limits."""
    for login, name in [
        ("jkx", "Jinnie Kim"),
        ("ann", "Ann Lee"),
        ("cy", "Cy Young"),
    ]:
        add_github_user(conn, login, name)
    add_item(conn, "P1", 1, "pr", "jkx", ts("2020-01-10T00:00"))
    add_item(conn, "P2", 2, "pr", "ann", ts("2020-02-10T00:00"))
    add_item(conn, "P3", 3, "pr", "ann", ts("2020-02-10T12:00"))
    add_item(conn, "P4", 4, "pr", None, ts("2020-03-10T00:00"))
    add_event(conn, "C1", "P2", "comment", "jkx", ts("2020-02-11T00:00"))
    add_event(conn, "R1", "P1", "review", "ann", ts("2020-01-11T00:00"))
    add_event(conn, "R2", "P4", "review", "cy", ts("2020-03-11T00:00"))
    add_event(conn, "C2", "P4", "comment", "cy", ts("2020-03-12T00:00"))
    # No profile name, so known by login.
    add_item(conn, "P6", 6, "pr", "solo", ts("2020-05-01T00:00"))
    # Only a commit and no login.
    add_commit(conn, "c1", ts("2020-01-01T00:00"), "Jinnie Commit", "jc@x.example")
    # Only an issue: never suggested.
    add_github_user(conn, "issa", "Jinnie Issue")
    add_item(conn, "I5", 5, "issue", "issa", ts("2020-03-01T00:00"))
    titles = {1: "Zip bindings", 2: "Manual", 3: "Alpha docs", 4: "Bot update"}
    for login, name, start, count in [
        ("fifty", "Fifty Prs", 100, 50),
        ("more", "Fiftyone Prs", 200, 51),
    ]:
        add_github_user(conn, login, name)
        for n in range(start, start + count):
            add_item(conn, f"P{n}", n, "pr", login, ts("2021-01-01T00:00") + n * 60)
    for n in range(10):
        add_github_user(conn, f"t{n}x", f"Topic Person{n}")
        add_item(conn, f"P{300 + n}", 300 + n, "pr", f"t{n}x", ts("2021-02-01T00:00"))
        titles[300 + n] = f"Topic PR {n}"
    for number, title in titles.items():
        conn.execute("UPDATE items SET title = ? WHERE number = ?", (title, number))

    themes = {"Documentation": [2, 3], "Python bindings": [1, 2], "Automation": [4]}
    themes["Unused"] = []
    themes |= {f"Topic {n}": [300 + n] for n in range(6)}
    for i, (name, numbers) in enumerate(themes.items()):
        conn.execute(
            "INSERT INTO themes (id, name, created_at) VALUES (?, ?, 0)",
            (f"t{i}", name),
        )
        conn.executemany(
            "INSERT INTO doc_themes VALUES (?, ?)",
            [(f"pr#{n}", f"t{i}") for n in numbers],
        )
    conn.execute(
        "INSERT INTO doc_tagging SELECT kind || '#' || number, 'h', 0 FROM items"
    )
    conn.commit()


@contextlib.contextmanager
def serve(directory: Path):
    """Serve a folder on localhost and yield its base URL."""

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = functools.partial(Quiet, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def build_search_page(tmp: Path, site: Path) -> None:
    path = tmp / f"{SEARCH}.toml"
    path.write_text(
        f'data_dir = "{(tmp / "data").as_posix()}"\n'
        f'[repo]\ngithub = "org/{SEARCH}"\nlabel = "Org {SEARCH}"\n'
        '[people]\nleave_out_option = { maintainer = "ann" }\n'
        "[themes]\nenabled = true\n"
    )
    cfg = config.load(path)
    conn = storage.connect(cfg.db_path)
    fill_search(conn)
    data = export.build(conn, cfg)
    conn.close()
    page.write(data, page.title(cfg), site / f"{cfg.slug}.html")


@contextlib.contextmanager
def served_site():
    """Build the fixture site into a temp dir, serve it, and yield its base URL."""
    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        for name in [*PROJECTS, UNLISTED]:
            (tmp / f"{name}.toml").write_text(
                f'data_dir = "{(tmp / "data").as_posix()}"\n'
                f'[repo]\ngithub = "org/{name}"\nlabel = "Org {name}"\n'
            )
            conn = storage.connect(config.load(tmp / f"{name}.toml").db_path)
            fill(conn, extra=name == PROJECTS[0])
            conn.close()
        names = ", ".join(f'"{p}.toml"' for p in PROJECTS)
        (tmp / "deploy.toml").write_text(
            f'projects = [{names}]\nindex = "{PROJECTS[0]}.toml"\n'
        )
        site = tmp / "site"
        deploy.build(deploy.load_list(tmp / "deploy.toml"), site)
        build_search_page(tmp, site)
        with serve(site) as url:
            yield url
