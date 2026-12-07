"""Flask app: the web UI plus a small JSON API over the book store."""

from datetime import date
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .store import BookStore, ConflictError, ValidationError

MAX_UPLOAD_MB = 2

ERROR_PAGES = {
    404: ("Page not found", "The page you're looking for doesn't exist or has moved."),
    500: ("Something went wrong", "An unexpected error happened on our side. Please try again in a moment."),
}


def create_app(store=None):
    app = Flask(__name__)
    app.config["STORE"] = store or BookStore()
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

    def db():
        return app.config["STORE"]

    def body():
        return request.get_json(silent=True) or {}

    def found(book):
        return (jsonify(book), 200) if book else not_found()

    @app.context_processor
    def globals_():
        return {"year": date.today().year}

    # ---------- Pages ----------
    @app.get("/")
    def index():
        return render_template("index.html", active="books")

    @app.get("/faq")
    def faq():
        return render_template("faq.html", active="faq")

    # ---------- Books API ----------
    @app.get("/api/books")
    def list_books():
        args = request.args
        return jsonify(db().query(args.get("q", ""), args.get("status") or None, args.get("sort") or None))

    @app.post("/api/books")
    def add_book():
        return jsonify(db().add(request.get_json(silent=True))), 201

    @app.get("/api/books/<int:book_id>")
    def get_book(book_id):
        return found(db().get(book_id))

    @app.put("/api/books/<int:book_id>")
    def update_book(book_id):
        return found(db().update(book_id, request.get_json(silent=True)))

    @app.delete("/api/books/<int:book_id>")
    def delete_book(book_id):
        return ("", 204) if db().delete(book_id) else not_found()

    @app.post("/api/books/<int:book_id>/lend")
    def lend_book(book_id):
        data = body()
        return found(db().lend(book_id, data.get("borrower"), data.get("days", 14)))

    @app.post("/api/books/<int:book_id>/return")
    def return_book(book_id):
        return found(db().return_book(book_id))

    @app.get("/api/stats")
    def stats():
        return jsonify(db().stats())

    # ---------- Import / export ----------
    @app.get("/api/export.<fmt>")
    def export(fmt):
        if fmt not in ("csv", "json"):
            return not_found()
        text = db().export_csv() if fmt == "csv" else db().export_json()
        filename = f"library-{date.today().isoformat()}.{fmt}"
        return Response(
            text,
            mimetype="text/csv" if fmt == "csv" else "application/json",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )

    @app.post("/api/import")
    def import_books():
        """Upload a .csv/.json file as 'file'. ?dry_run=1 only validates."""
        upload = request.files.get("file")
        if not upload or not upload.filename:
            raise ValidationError("choose a .csv or .json file")
        fmt = Path(upload.filename).suffix.lower().lstrip(".")
        if fmt not in ("csv", "json"):
            raise ValidationError("file must end in .csv or .json")
        try:
            text = upload.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise ValidationError("file must be saved as UTF-8 text") from None
        dry_run = request.args.get("dry_run") == "1"
        books = db().import_text(text, fmt, dry_run=dry_run)
        return jsonify(count=len(books), dry_run=dry_run), 200 if dry_run else 201

    # ---------- Errors: JSON for /api, pages for everything else ----------
    def is_api():
        return request.path.startswith("/api/")

    def error_page(code):
        heading, message = ERROR_PAGES[code]
        return render_template("error.html", code=code, heading=heading, message=message), code

    @app.errorhandler(ValidationError)
    def bad_request(err):
        return jsonify(error=str(err)), 400

    @app.errorhandler(ConflictError)
    def conflict(err):
        return jsonify(error=str(err)), 409

    @app.errorhandler(413)
    def too_large(_err):
        return jsonify(error=f"file is too large (max {MAX_UPLOAD_MB} MB)"), 413

    @app.errorhandler(404)
    def not_found(_err=None):
        return (jsonify(error="not found"), 404) if is_api() else error_page(404)

    @app.errorhandler(HTTPException)
    def http_error(err):
        if is_api():
            return jsonify(error=err.description), err.code
        return error_page(404) if err.code == 404 else err

    @app.errorhandler(500)
    def server_error(_err):
        return (jsonify(error="internal server error"), 500) if is_api() else error_page(500)

    return app
