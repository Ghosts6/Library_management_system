![baner](https://github.com/Ghosts6/Local-website/blob/main/img/Baner.png)

# 📖 Library Management System

A simple, clean library manager with a **web app** and a **command-line interface**. Keep track of your books, lend them to people, see what's overdue, and import or export your whole library.

It's built with [Flask](https://flask.palletsprojects.com/) and stores everything in a single JSON file, so there's no database, Docker or extra services to set up.

> Earlier versions of this project (C, C++, Bash, Java, JavaScript, Python and Django) are kept in [`legacy/`](legacy/) and on the [`legacy`](https://github.com/Ghosts6/Library_management_system/tree/legacy) branch.

## ✨ Features

- **Books**: add, edit, delete and search by title, author, genre or borrower
- **Lending**: lend a book with a due date, mark it returned, and spot overdue books at a glance
- **Filter & sort**: show all, available, on loan or overdue books, sorted by title, author, year or newest
- **Import & export**: CSV for spreadsheets, JSON for backups; imports are checked before anything is saved
- **Web UI**: responsive, keyboard friendly, light and dark mode, with a built-in FAQ
- **CLI**: every feature is also available from the terminal, using the same data

## 🚀 Quick start

Requires Python 3.9+.

```bash
git clone https://github.com/Ghosts6/Library_management_system.git
cd Library_management_system

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m library serve          # open http://127.0.0.1:5050
```

## 🖥️ Command line

```bash
python -m library --help
```

| Command | What it does |
|---|---|
| `add --title T --author A [--genre G] [--year Y] [--edition E]` | Add a book |
| `list [--status available\|on_loan\|overdue] [--sort title\|author\|year\|newest]` | List books |
| `search QUERY` | Search title, author, genre or borrower |
| `show ID` | Show one book |
| `update ID [--title ...] [--genre ...]` | Change a book's details |
| `delete ID` | Delete a book |
| `lend ID --to NAME [--days 14]` | Lend a book |
| `return ID` | Mark a book as returned |
| `stats` | Totals: books, available, on loan, overdue |
| `export [--format csv\|json] [-o FILE]` | Export the library |
| `import FILE` | Import books from a `.csv` or `.json` file |
| `serve [--host H] [--port 5050] [--debug]` | Run the web app |

## 🔌 API

The web UI uses a small JSON API, which you can also call directly.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/books?q=&status=&sort=` | List, search, filter and sort books |
| `POST` | `/api/books` | Add a book |
| `GET` `PUT` `DELETE` | `/api/books/<id>` | Get, update or delete a book |
| `POST` | `/api/books/<id>/lend` | Lend a book: `{"borrower": "Sara", "days": 14}` |
| `POST` | `/api/books/<id>/return` | Mark a book as returned |
| `GET` | `/api/stats` | Library totals |
| `GET` | `/api/export.csv`, `/api/export.json` | Download the library |
| `POST` | `/api/import[?dry_run=1]` | Upload a file (`file` field); `dry_run` only validates |

Errors come back as `{"error": "..."}` with a `400`, `404`, `409` or `413` status.

## 📁 Project structure

```
library/
  store.py        JSON storage, validation, lending, import/export
  web.py          Flask app: pages, API and error handling
  cli.py          Command-line interface
  templates/      Books page, FAQ, 404/500 pages
  static/         CSS and JavaScript (no build step)
tests/            pytest suite
legacy/           Earlier implementations in other languages
```

Books are stored in `data/books.json`, which is created on first use. To use a different file, set the `LIBRARY_DATA` environment variable or pass `--data PATH` to the CLI.

## 🧪 Tests

```bash
python -m pytest
```

## 📏 Data modeling

Data modeling is a critical part of software development: it shapes how information is structured, stored and accessed. Across the versions of this project, books have been stored in several different ways, each with its own trade-offs.

**1. OOP attributes**: Object-oriented programming encapsulates data in objects alongside the behaviour that uses it. This gives a modular, organized model, but keeping data consistent across objects and maintaining proper encapsulation takes care. Used in [`legacy/c++/library.cpp`](legacy/c++/library.cpp) and [`legacy/java/LibraryManagement.java`](legacy/java/LibraryManagement.java).

**2. Data structures**: Arrays, structs and linked lists each offer different advantages for organizing data in memory. They give fast, direct access, but the structure has to match the application's needs. Used in [`legacy/c/library.c`](legacy/c/library.c).

**3. File-based storage**: Files are a simple, portable way to persist data with no extra software. Scalability and concurrent access become harder as data grows, so the file format and write strategy matter. Used in [`legacy/python/library.py`](legacy/python/library.py) and [`legacy/bash/library.sh`](legacy/bash/library.sh), and in the **current version**, which keeps the library in one JSON file and writes it atomically so a crash never leaves a half-written file.

**4. Databases**: Databases offer indexing, transactions and query optimization. Choosing between relational (RDBMS) and non-relational systems depends on the application, and setup and maintenance add complexity. Used in [`legacy/python/library_2.py`](legacy/python/library_2.py), the [`legacy/js`](legacy/js) app and the [`legacy/django`](legacy/django) project.

**Conclusion**: Effective data modeling depends on choosing the storage method that fits the job. Understanding the strengths and weaknesses of OOP attributes, data structures, files and databases makes it possible to design storage that is robust and no more complex than it needs to be. For a small personal library, a single JSON file turned out to be the simplest reliable choice.

## ⏯️ Video

<!-- New demo video (web UI and CLI) goes here -->

Demo of the earlier Django version:

[library.webm](https://github.com/Ghosts6/Library_management_system/assets/95994481/18f40d1b-4e9a-4860-847e-22f7942b19a5)

## 👤 Author

Made by [Ghosts6](https://github.com/Ghosts6).
