import io
from datetime import date, timedelta

import pytest

from library.cli import main
from library.store import BookStore, ConflictError, ValidationError
from library.web import create_app


@pytest.fixture
def store(tmp_path):
    return BookStore(tmp_path / "books.json")


@pytest.fixture
def client(store):
    return create_app(store).test_client()


def test_store_crud(store):
    book = store.add({"title": "Dune", "author": "Herbert", "year": "1965"})
    assert book == {"id": 1, "title": "Dune", "author": "Herbert", "year": 1965, "status": "available"}
    assert store.get(1) == book
    assert store.update(1, {"genre": "Sci-Fi"})["genre"] == "Sci-Fi"
    assert store.search("sci") == [store.get(1)]
    assert store.delete(1) is True
    assert store.all() == []
    assert store.delete(1) is False


def test_ids_are_not_reused(store):
    store.add({"title": "A", "author": "X"})
    store.delete(1)
    assert store.add({"title": "B", "author": "Y"})["id"] == 2


def test_api_flow(client):
    r = client.post("/api/books", json={"title": "Dune", "author": "Herbert"})
    assert r.status_code == 201
    assert client.get("/api/books").get_json()[0]["title"] == "Dune"
    assert client.get("/api/books?q=herb").get_json()[0]["id"] == 1
    assert client.put("/api/books/1", json={"edition": 2}).get_json()["edition"] == 2
    assert client.delete("/api/books/1").status_code == 204
    assert client.get("/api/books/1").status_code == 404


def test_update_clears_optional_and_rejects_blank_required(store):
    store.add({"title": "Dune", "author": "Herbert", "genre": "Sci-Fi"})
    assert "genre" not in store.update(1, {"genre": None})
    with pytest.raises(Exception):
        store.update(1, {"title": ""})
    assert store.get(1)["title"] == "Dune"


def test_index_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/theme.js").status_code == 200


def test_api_validation(client):
    assert client.post("/api/books", json={"title": "No author"}).status_code == 400
    assert client.post("/api/books", json={"title": "T", "author": "A", "year": "x"}).status_code == 400
    assert client.post("/api/books", data="not json").status_code == 400


def test_cli(tmp_path, capsys):
    data = str(tmp_path / "books.json")
    assert main(["--data", data, "add", "--title", "Dune", "--author", "Herbert"]) == 0
    assert main(["--data", data, "list"]) == 0
    assert "[1] Dune by Herbert" in capsys.readouterr().out
    assert main(["--data", data, "delete", "9"]) == 1


# ---------- lending ----------
def test_lend_and_return(store):
    store.add({"title": "Dune", "author": "Herbert"})
    today = date(2026, 1, 1)
    book = store.lend(1, "Alex", days=7, today=today)
    assert book["loan"] == {"borrower": "Alex", "since": "2026-01-01", "due": "2026-01-08"}
    with pytest.raises(ConflictError):
        store.lend(1, "Sam")
    assert "loan" not in store.return_book(1)
    with pytest.raises(ConflictError):
        store.return_book(1)
    assert store.lend(99, "Alex") is None


def test_lend_validation(store):
    store.add({"title": "Dune", "author": "Herbert"})
    for borrower, days in (("", 7), ("Alex", 0), ("Alex", "x"), ("Alex", 400)):
        with pytest.raises(ValidationError):
            store.lend(1, borrower, days)


def test_status_filters_sort_and_stats(store):
    store.add_many([
        {"title": "B", "author": "Zed", "year": 2000},
        {"title": "A", "author": "Amy", "year": 1990},
        {"title": "C", "author": "Max"},
    ])
    store.lend(1, "Alex", days=3, today=date.today() - timedelta(days=10))  # overdue
    store.lend(2, "Sam")
    ids = lambda books: [b["id"] for b in books]  # noqa: E731
    assert ids(store.query(status="available")) == [3]
    assert ids(store.query(status="on_loan")) == [1, 2]
    assert ids(store.query(status="overdue")) == [1]
    assert ids(store.query(sort="title")) == [2, 1, 3]
    assert ids(store.query(sort="newest")) == [3, 2, 1]
    assert ids(store.query("sam")) == [2]  # search by borrower
    assert store.stats() == {"total": 3, "available": 1, "borrowed": 1, "overdue": 1, "on_loan": 2}
    with pytest.raises(ValidationError):
        store.query(status="lost")


def test_editing_keeps_loan(store):
    store.add({"title": "Dune", "author": "Herbert"})
    store.lend(1, "Alex")
    assert store.update(1, {"genre": "Sci-Fi"})["loan"]["borrower"] == "Alex"


# ---------- import / export ----------
def test_csv_round_trip(store, tmp_path):
    store.add({"title": "Dune", "author": "Herbert", "year": 1965})
    store.lend(1, "Alex")
    csv_text = store.export_csv()
    assert "Alex" in csv_text.splitlines()[1]
    other = BookStore(tmp_path / "other.json")
    added = other.import_text(csv_text, "csv")
    assert [(b["title"], b["year"], b["status"]) for b in added] == [("Dune", 1965, "available")]


def test_import_is_all_or_nothing(store):
    with pytest.raises(ValidationError):
        store.import_text('[{"title": "Ok", "author": "A"}, {"title": "No author"}]', "json")
    assert store.all() == []


# ---------- web API for new features ----------
def test_api_lending_and_stats(client):
    client.post("/api/books", json={"title": "Dune", "author": "Herbert"})
    r = client.post("/api/books/1/lend", json={"borrower": "Alex", "days": 7})
    assert r.status_code == 200 and r.get_json()["status"] == "borrowed"
    assert client.post("/api/books/1/lend", json={"borrower": "Sam"}).status_code == 409
    assert client.post("/api/books/1/lend", json={}).status_code == 400
    assert client.get("/api/books?status=on_loan").get_json()[0]["id"] == 1
    assert client.get("/api/stats").get_json()["on_loan"] == 1
    assert client.post("/api/books/1/return").status_code == 200
    assert client.post("/api/books/1/return").status_code == 409
    assert client.post("/api/books/9/return").status_code == 404
    assert client.get("/api/books?status=nope").status_code == 400


def test_api_export(client):
    client.post("/api/books", json={"title": "Dune", "author": "Herbert"})
    r = client.get("/api/export.csv")
    assert r.mimetype == "text/csv"
    assert "attachment; filename=library-" in r.headers["Content-Disposition"]
    assert "Dune" in r.get_data(as_text=True)
    r = client.get("/api/export.json")
    assert r.mimetype == "application/json"
    assert r.get_json() == [{"title": "Dune", "author": "Herbert"}]
    assert client.get("/api/export.xml").status_code == 404


# ---------- CLI for new features ----------
def test_cli_lending_and_import_export(tmp_path, capsys):
    data = str(tmp_path / "books.json")
    run = lambda *a: main(["--data", data, *a])  # noqa: E731
    run("add", "--title", "Dune", "--author", "Herbert")
    assert run("lend", "1", "--to", "Alex", "--days", "7") == 0
    assert run("lend", "1", "--to", "Sam") == 1
    assert run("list", "--status", "on_loan") == 0
    assert "on loan: Alex" in capsys.readouterr().out
    assert run("return", "1") == 0
    assert run("stats") == 0
    assert "Books: 1  Available: 1" in capsys.readouterr().out
    out = tmp_path / "books.csv"
    assert run("export", "-o", str(out)) == 0
    assert run("import", str(out)) == 0
    assert run("import", str(tmp_path / "missing.csv")) == 1
    run("list")
    assert "[2] Dune" in capsys.readouterr().out


# ---------- web import ----------
def upload(client, name, content, dry_run=False):
    url = "/api/import" + ("?dry_run=1" if dry_run else "")
    return client.post(url, data={"file": (io.BytesIO(content.encode()), name)},
                       content_type="multipart/form-data")


def test_api_import(client, store):
    csv_text = "title,author,year\nDune,Herbert,1965\nEmma,Austen,\n"
    r = upload(client, "books.csv", csv_text, dry_run=True)
    assert r.status_code == 200 and r.get_json() == {"count": 2, "dry_run": True}
    assert store.all() == []  # dry run saves nothing
    r = upload(client, "books.csv", csv_text)
    assert r.status_code == 201 and r.get_json()["count"] == 2
    assert [b["title"] for b in store.all()] == ["Dune", "Emma"]


def test_api_import_errors(client, store):
    assert client.post("/api/import").status_code == 400
    assert upload(client, "books.txt", "x").status_code == 400
    assert upload(client, "books.json", "{not json").status_code == 400
    assert upload(client, "books.csv", "title,author\n").get_json()["error"].endswith("no books found in the file")
    r = upload(client, "books.csv", "title,author\nA,B\nC,\n")
    assert r.status_code == 400 and "book 2" in r.get_json()["error"]
    assert store.all() == []
    big = "title,author\n" + "x" * (3 * 1024 * 1024)
    assert upload(client, "big.csv", big).status_code == 413


# ---------- pages ----------
def test_pages(client):
    for path, text in (("/", b"<h1>Books</h1>"), ("/faq", b"How do I add a book?")):
        r = client.get(path)
        assert r.status_code == 200 and text in r.data
        assert b"github.com/Ghosts6" in r.data  # footer
        assert b"theme-toggle" in r.data


def test_404_page_and_api(client):
    r = client.get("/nope")
    assert r.status_code == 404 and b"Page not found" in r.data
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.get_json() == {"error": "not found"}
    assert client.delete("/api/stats").get_json()["error"]  # 405 as JSON


def test_500_page_and_api(store):
    app = create_app(store)

    @app.get("/boom")
    def boom():
        raise RuntimeError("boom")

    @app.get("/api/boom")
    def api_boom():
        raise RuntimeError("boom")

    client = app.test_client()
    r = client.get("/boom")
    assert r.status_code == 500 and b"Something went wrong" in r.data
    r = client.get("/api/boom")
    assert r.status_code == 500 and r.get_json() == {"error": "internal server error"}
