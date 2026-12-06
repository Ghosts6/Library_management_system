"""JSON-file storage for books. Shared by the web app and the CLI."""

import csv
import io
import json
import os
import tempfile
import threading
from datetime import date, timedelta
from pathlib import Path

DEFAULT_PATH = Path(os.environ.get("LIBRARY_DATA", "data/books.json"))

FIELDS = ("title", "author", "genre", "edition", "year")
REQUIRED = ("title", "author")
INT_FIELDS = ("edition", "year")

STATUSES = ("available", "borrowed", "overdue")
# Filters accepted by query(); "on_loan" covers borrowed and overdue.
FILTERS = {
    "available": {"available"},
    "on_loan": {"borrowed", "overdue"},
    "borrowed": {"borrowed"},
    "overdue": {"overdue"},
}
SORTS = {
    "title": lambda b: b["title"].lower(),
    "author": lambda b: b["author"].lower(),
    "year": lambda b: b.get("year") or 0,
    "newest": lambda b: -b["id"],
}
DEFAULT_LOAN_DAYS = 14
CSV_COLUMNS = ("id", *FIELDS, "status", "borrower", "due")


class ValidationError(ValueError):
    """Bad input (HTTP 400)."""


class ConflictError(ValueError):
    """Action not possible in the book's current state (HTTP 409)."""


def clean(data, partial=False):
    """Validate input and return only known fields with proper types."""
    if not isinstance(data, dict):
        raise ValidationError("book data must be an object")
    book = {}
    for field in FIELDS:
        if field not in data or data[field] in (None, ""):
            if field in REQUIRED and (not partial or field in data):
                raise ValidationError(f"'{field}' is required")
            continue
        value = data[field]
        if field in INT_FIELDS:
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise ValidationError(f"'{field}' must be a number") from None
        else:
            value = str(value).strip()
            if not value and field in REQUIRED:
                raise ValidationError(f"'{field}' is required")
        book[field] = value
    return book


def clean_all(items):
    """Clean a list of books; errors name the failing book when there are several."""
    books = []
    for number, item in enumerate(items, 1):
        try:
            books.append(clean(item))
        except ValidationError as err:
            raise ValidationError(f"book {number}: {err}" if len(items) > 1 else str(err)) from None
    return books


def status(book, today=None):
    loan = book.get("loan")
    if not loan:
        return "available"
    today = today or date.today()
    return "overdue" if date.fromisoformat(loan["due"]) < today else "borrowed"


def with_status(book, today=None):
    return {**book, "status": status(book, today)}


class BookStore:
    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)
        self._lock = threading.Lock()

    # ---------- file I/O ----------
    def _load(self):
        if not self.path.exists():
            return {"next_id": 1, "books": []}
        with self.path.open(encoding="utf-8") as f:
            return json.load(f)

    def _save(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temp file then rename, so a crash never leaves half a file.
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)

    def _edit(self, book_id, change):
        """Apply change(book) to one book under the lock and save. None if missing."""
        with self._lock:
            db = self._load()
            for book in db["books"]:
                if book["id"] == book_id:
                    change(book)
                    self._save(db)
                    return with_status(book)
        return None

    # ---------- queries ----------
    def all(self):
        return [with_status(b) for b in self._load()["books"]]

    def get(self, book_id):
        return next((b for b in self.all() if b["id"] == book_id), None)

    def search(self, query):
        return self.query(q=query)

    def query(self, q="", status=None, sort=None):
        if status and status not in FILTERS:
            raise ValidationError(f"status must be one of: {', '.join(FILTERS)}")
        if sort and sort not in SORTS:
            raise ValidationError(f"sort must be one of: {', '.join(SORTS)}")
        books = self.all()
        q = (q or "").lower().strip()
        if q:
            books = [
                b for b in books
                if any(q in str(b.get(f, "")).lower() for f in ("title", "author", "genre"))
                or q in b.get("loan", {}).get("borrower", "").lower()
            ]
        if status:
            books = [b for b in books if b["status"] in FILTERS[status]]
        if sort:
            books.sort(key=SORTS[sort])
        return books

    def stats(self):
        books = self.all()
        counts = {s: sum(b["status"] == s for b in books) for s in STATUSES}
        return {"total": len(books), **counts, "on_loan": counts["borrowed"] + counts["overdue"]}

    # ---------- changes ----------
    def add(self, data):
        return self.add_many([data])[0]

    def add_many(self, items):
        books = clean_all(items)  # validate all before writing any
        with self._lock:
            db = self._load()
            added = []
            for book in books:
                book = {"id": db["next_id"], **book}
                db["next_id"] += 1
                db["books"].append(book)
                added.append(with_status(book))
            self._save(db)
        return added

    def update(self, book_id, data):
        changes = clean(data, partial=True)
        # Optional fields sent as empty/null are cleared.
        cleared = [f for f in FIELDS if f in data and f not in changes]

        def change(book):
            book.update(changes)
            for field in cleared:
                book.pop(field, None)

        return self._edit(book_id, change)

    def delete(self, book_id):
        with self._lock:
            db = self._load()
            remaining = [b for b in db["books"] if b["id"] != book_id]
            if len(remaining) == len(db["books"]):
                return False
            db["books"] = remaining
            self._save(db)
        return True

    def lend(self, book_id, borrower, days=DEFAULT_LOAN_DAYS, today=None):
        borrower = (borrower or "").strip()
        if not borrower:
            raise ValidationError("'borrower' is required")
        try:
            days = int(days)
        except (TypeError, ValueError):
            raise ValidationError("'days' must be a number") from None
        if not 1 <= days <= 365:
            raise ValidationError("'days' must be between 1 and 365")
        today = today or date.today()

        def change(book):
            if book.get("loan"):
                raise ConflictError(f"already lent to {book['loan']['borrower']}")
            book["loan"] = {
                "borrower": borrower,
                "since": today.isoformat(),
                "due": (today + timedelta(days=days)).isoformat(),
            }

        return self._edit(book_id, change)

    def return_book(self, book_id):
        def change(book):
            if not book.pop("loan", None):
                raise ConflictError("book is not on loan")

        return self._edit(book_id, change)

    # ---------- import / export ----------
    def export_csv(self):
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for book in self.all():
            loan = book.get("loan", {})
            writer.writerow({**book, "borrower": loan.get("borrower", ""), "due": loan.get("due", "")})
        return out.getvalue()

    def export_json(self):
        return json.dumps([{k: b[k] for k in FIELDS if k in b} for b in self.all()], indent=2, ensure_ascii=False)

    def import_text(self, text, fmt, dry_run=False):
        """Import books from CSV or JSON text. Only book fields are imported.

        With dry_run=True the file is validated and the books that would be
        added are returned, but nothing is saved.
        """
        if fmt == "csv":
            items = list(csv.DictReader(io.StringIO(text)))
        elif fmt == "json":
            try:
                items = json.loads(text)
            except json.JSONDecodeError as err:
                raise ValidationError(f"invalid JSON: {err}") from None
            if not isinstance(items, list):
                raise ValidationError("JSON must be a list of books")
        else:
            raise ValidationError("format must be csv or json")
        if not items:
            raise ValidationError("no books found in the file")
        try:
            return clean_all(items) if dry_run else self.add_many(items)
        except ValidationError as err:
            raise ValidationError(f"import failed, nothing added: {err}") from None
