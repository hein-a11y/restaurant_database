"""WSGI web application and HTTP server for the restaurant database system."""

from __future__ import annotations

import argparse
import os
import socketserver
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import parse_qs, urlencode
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import db
import views

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

STATUS_MESSAGES: dict[str, tuple[str, str]] = {
    "restaurant_added": ("レストラン情報を登録しました。", "success"),
    "station_added": ("新しい駅を選択肢に追加しました。", "success"),
    "review_deleted": ("レストラン情報を削除しました。", "success"),
}


class ThreadingWSGIServer(socketserver.ThreadingMixIn, WSGIServer):
    """Multi-threaded WSGI server suitable for concurrent browser connections."""

    daemon_threads = True


def _read_post_form(environ: dict) -> dict[str, str]:
    try:
        length = int(environ.get("CONTENT_LENGTH") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        return {}
    # Guard against oversized payloads (max 64 KB)
    body = environ["wsgi.input"].read(min(length, 65536)).decode("utf-8", errors="replace")
    parsed = parse_qs(body, keep_blank_values=True)
    return {k: v[0] if v else "" for k, v in parsed.items()}


def _redirect(
    start_response: Callable,
    location: str,
) -> list[bytes]:
    start_response("303 See Other", [("Location", location)])
    return [b""]


def _html_response(
    start_response: Callable,
    html_body: str,
    status: str = "200 OK",
) -> list[bytes]:
    payload = html_body.encode("utf-8")
    headers = [
        ("Content-Type", "text/html; charset=utf-8"),
        ("Content-Length", str(len(payload))),
    ]
    start_response(status, headers)
    return [payload]


def create_app(db_path: str | Path | None = None) -> Callable:
    """Create and initialize a WSGI application bound to the given SQLite DB path."""
    db.init_db(db_path)

    def application(environ: dict, start_response: Callable) -> Iterable[bytes]:
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "/") or "/"
        query = parse_qs(environ.get("QUERY_STRING", ""), keep_blank_values=True)

        # Static CSS asset
        if method == "GET" and path == "/static/style.css":
            css_file = STATIC_DIR / "style.css"
            if css_file.is_file():
                data = css_file.read_bytes()
                start_response(
                    "200 OK",
                    [
                        ("Content-Type", "text/css; charset=utf-8"),
                        ("Content-Length", str(len(data))),
                    ],
                )
                return [data]

        # Health check endpoint (handy for EC2 / load balancers)
        if method == "GET" and path == "/health":
            body = b'{"status":"ok"}'
            start_response(
                "200 OK",
                [
                    ("Content-Type", "application/json; charset=utf-8"),
                    ("Content-Length", str(len(body))),
                ],
            )
            return [body]

        # Main index & station restaurant listing
        if method == "GET" and path == "/":
            raw_station_id = (query.get("station_id") or [""])[0].strip()
            status_code = (query.get("status") or [""])[0].strip()

            flash_message: str | None = None
            flash_type = "success"
            if status_code in STATUS_MESSAGES:
                flash_message, flash_type = STATUS_MESSAGES[status_code]

            selected_station = None
            station_id_int: int | None = None
            if raw_station_id:
                try:
                    station_id_int = int(raw_station_id)
                    selected_station = db.get_station(station_id_int, db_path)
                except ValueError:
                    selected_station = None

                if selected_station is None:
                    station_id_int = None
                    flash_message = "指定された駅が見つかりませんでした。"
                    flash_type = "error"

            stations = db.list_stations(db_path)
            restaurants = db.list_restaurants(station_id=station_id_int, db_path=db_path)

            page = views.render_index_page(
                stations=stations,
                restaurants=restaurants,
                selected_station=selected_station,
                flash_message=flash_message,
                flash_type=flash_type,
            )
            return _html_response(start_response, page)

        # Register "○○駅の近くの△△というレストランは□□だ"
        if method == "POST" and path == "/restaurants":
            form = _read_post_form(environ)
            raw_station_id = form.get("station_id", "").strip()
            restaurant_name = form.get("restaurant_name", "")
            description = form.get("description", "")

            try:
                station_id = int(raw_station_id)
            except ValueError:
                station_id = -1

            try:
                db.add_restaurant_info(
                    station_id=station_id,
                    restaurant_name=restaurant_name,
                    description=description,
                    db_path=db_path,
                )
                params = urlencode({"station_id": station_id, "status": "restaurant_added"})
                return _redirect(start_response, f"/?{params}")
            except ValueError as exc:
                stations = db.list_stations(db_path)
                selected_station = db.get_station(station_id, db_path) if station_id > 0 else None
                restaurants = db.list_restaurants(
                    station_id=selected_station["id"] if selected_station else None,
                    db_path=db_path,
                )
                page = views.render_index_page(
                    stations=stations,
                    restaurants=restaurants,
                    selected_station=selected_station,
                    form_station_id=station_id if station_id > 0 else None,
                    form_restaurant_name=restaurant_name,
                    form_description=description,
                    flash_message=str(exc),
                    flash_type="error",
                )
                return _html_response(start_response, page, status="400 Bad Request")

        # Add a new station to the master list
        if method == "POST" and path == "/stations":
            form = _read_post_form(environ)
            station_name = form.get("station_name", "")
            try:
                new_station_id = db.add_station(station_name, db_path=db_path)
                params = urlencode({"station_id": new_station_id, "status": "station_added"})
                return _redirect(start_response, f"/?{params}")
            except ValueError as exc:
                stations = db.list_stations(db_path)
                restaurants = db.list_restaurants(db_path=db_path)
                page = views.render_index_page(
                    stations=stations,
                    restaurants=restaurants,
                    flash_message=str(exc),
                    flash_type="error",
                )
                return _html_response(start_response, page, status="400 Bad Request")

        # Delete a review entry
        if method == "POST" and path == "/reviews/delete":
            form = _read_post_form(environ)
            raw_review_id = form.get("review_id", "").strip()
            return_station_id = form.get("return_station_id", "").strip()
            try:
                review_id = int(raw_review_id)
                db.delete_review(review_id, db_path=db_path)
            except ValueError:
                pass

            query_dict: dict[str, str] = {"status": "review_deleted"}
            if return_station_id.isdigit():
                query_dict["station_id"] = return_station_id
            return _redirect(start_response, f"/?{urlencode(query_dict)}")

        # 404 Not Found
        not_found_html = """<!DOCTYPE html>
<html lang="ja">
<head><meta charset="UTF-8"><title>404 Not Found</title>
<link rel="stylesheet" href="/static/style.css"></head>
<body>
<main class="container" style="padding-top:3rem;">
  <div class="card">
    <h1 class="card-title">ページが見つかりません (404)</h1>
    <p><a href="/">トップページへ戻る</a></p>
  </div>
</main>
</body></html>"""
        return _html_response(start_response, not_found_html, status="404 Not Found")

    return application


_default_app: Callable | None = None


def application(environ: dict, start_response: Callable) -> Iterable[bytes]:
    """Lazy WSGI callable for external WSGI servers (e.g. gunicorn app:application)."""
    global _default_app
    if _default_app is None:
        _default_app = create_app()
    return _default_app(environ, start_response)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Restaurant Database web server.")
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "0.0.0.0"),
        help="Bind host address (default: 0.0.0.0 for EC2 accessibility)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8000")),
        help="Bind port number (default: 8000)",
    )
    args = parser.parse_args()

    app = create_app()
    with make_server(
        args.host,
        args.port,
        app,
        server_class=ThreadingWSGIServer,
        handler_class=WSGIRequestHandler,
    ) as httpd:
        print(f"Restaurant Database Server running at http://{args.host}:{args.port}/")
        print("Press Ctrl+C to stop.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down server.")


if __name__ == "__main__":
    main()
