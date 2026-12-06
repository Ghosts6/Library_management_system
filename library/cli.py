"""Command-line interface: python -m library <command> ..."""

import argparse
import sys
from pathlib import Path

from .store import DEFAULT_LOAN_DAYS, FILTERS, SORTS, BookStore, ConflictError, ValidationError


def fmt(book):
    extra = ", ".join(f"{k}: {book[k]}" for k in ("genre", "edition", "year") if k in book)
    line = f"[{book['id']}] {book['title']} by {book['author']}"
    if extra:
        line += f" ({extra})"
    loan = book.get("loan")
    if loan:
        label = "OVERDUE" if book["status"] == "overdue" else "on loan"
        line += f" — {label}: {loan['borrower']}, due {loan['due']}"
    return line


def print_books(books):
    if not books:
        print("No books found.")
    for book in books:
        print(fmt(book))


def add_fields(parser, required):
    parser.add_argument("--title", required=required)
    parser.add_argument("--author", required=required)
    parser.add_argument("--genre")
    parser.add_argument("--edition", type=int)
    parser.add_argument("--year", type=int)


def add_filters(parser):
    parser.add_argument("--status", choices=list(FILTERS))
    parser.add_argument("--sort", choices=list(SORTS))


def build_parser():
    p = argparse.ArgumentParser(prog="library", description="Simple library manager")
    p.add_argument("--data", help="path to the JSON data file")
    sub = p.add_subparsers(dest="command", required=True, metavar="command")

    add_fields(sub.add_parser("add", help="add a book"), required=True)
    add_filters(sub.add_parser("list", help="list books"))

    search = sub.add_parser("search", help="search title, author, genre or borrower")
    search.add_argument("query")
    add_filters(search)

    sub.add_parser("show", help="show one book").add_argument("id", type=int)

    upd = sub.add_parser("update", help="update a book")
    upd.add_argument("id", type=int)
    add_fields(upd, required=False)

    sub.add_parser("delete", help="delete a book").add_argument("id", type=int)

    lend = sub.add_parser("lend", help="lend a book to someone")
    lend.add_argument("id", type=int)
    lend.add_argument("--to", required=True, dest="borrower", help="borrower name")
    lend.add_argument("--days", type=int, default=DEFAULT_LOAN_DAYS, help="loan length (default 14)")

    sub.add_parser("return", help="mark a book as returned").add_argument("id", type=int)
    sub.add_parser("stats", help="show library totals")

    exp = sub.add_parser("export", help="export books as CSV or JSON")
    exp.add_argument("--format", choices=("csv", "json"), default="csv")
    exp.add_argument("-o", "--output", help="file to write (default: print)")

    imp = sub.add_parser("import", help="import books from a .csv or .json file")
    imp.add_argument("file")

    serve = sub.add_parser("serve", help="run the web app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=5050)
    serve.add_argument("--debug", action="store_true")
    return p


def run(args, store):
    fields = {k: getattr(args, k, None) for k in ("title", "author", "genre", "edition", "year")}
    fields = {k: v for k, v in fields.items() if v is not None}
    cmd = args.command

    if cmd == "add":
        print("Added:", fmt(store.add(fields)))
    elif cmd == "list":
        print_books(store.query(status=args.status, sort=args.sort))
    elif cmd == "search":
        print_books(store.query(args.query, args.status, args.sort))
    elif cmd == "show":
        print(fmt(require(store.get(args.id), args.id)))
    elif cmd == "update":
        print("Updated:", fmt(require(store.update(args.id, fields), args.id)))
    elif cmd == "delete":
        if not store.delete(args.id):
            raise LookupError(f"no book with id {args.id}")
        print(f"Deleted book {args.id}.")
    elif cmd == "lend":
        print("Lent:", fmt(require(store.lend(args.id, args.borrower, args.days), args.id)))
    elif cmd == "return":
        print("Returned:", fmt(require(store.return_book(args.id), args.id)))
    elif cmd == "stats":
        s = store.stats()
        print(f"Books: {s['total']}  Available: {s['available']}  On loan: {s['on_loan']}  Overdue: {s['overdue']}")
    elif cmd == "export":
        text = store.export_csv() if args.format == "csv" else store.export_json() + "\n"
        if args.output:
            Path(args.output).write_text(text, encoding="utf-8")
            print(f"Exported {store.stats()['total']} books to {args.output}.")
        else:
            sys.stdout.write(text)
    elif cmd == "import":
        path = Path(args.file)
        try:
            text = path.read_text(encoding="utf-8-sig")
        except OSError as err:
            raise LookupError(f"cannot read {path}: {err.strerror}") from None
        added = store.import_text(text, path.suffix.lower().lstrip("."))
        print(f"Imported {len(added)} books.")
    elif cmd == "serve":
        from .web import create_app
        create_app(store).run(host=args.host, port=args.port, debug=args.debug)


def require(book, book_id):
    if not book:
        raise LookupError(f"no book with id {book_id}")
    return book


def main(argv=None):
    args = build_parser().parse_args(argv)
    store = BookStore(args.data) if args.data else BookStore()
    try:
        run(args, store)
    except (ValidationError, ConflictError, LookupError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
