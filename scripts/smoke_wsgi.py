"""Carga api/index.py como lo hace Vercel (proceso limpio, sin DEBUG) y pide rutas clave por WSGI.

Uso: SECRET_KEY=… ENCRYPTION_KEY=… CRON_SECRET=… DATABASE_URL=… python scripts/smoke_wsgi.py
La base debe estar migrada. No escribe datos.
"""

import importlib.util
import json
import os
import sys
from pathlib import Path
from wsgiref.util import setup_testing_defaults

HOST = "racha-smoke.vercel.app"
CHECKS = [
    ("/api/auth/csrf", 204),
    ("/api/auth/me", 401),
    ("/api/game/dashboard", 401),
    ("/api/cron/tick", 401),
    ("/api/v1/openapi.json", 200),
    ("/api/v1/docs", 200),
    ("/api/v1/players", 401),
    ("/api/no-existe", 404),
]


def load_app():
    os.environ.pop("DEBUG", None)
    os.environ["VERCEL_URL"] = HOST
    entry = Path(__file__).resolve().parent.parent / "api" / "index.py"
    spec = importlib.util.spec_from_file_location("vercel_entry", entry)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app


def get(app, path):
    environ = {"HTTP_HOST": HOST, "PATH_INFO": path, "HTTP_X_FORWARDED_PROTO": "https"}
    setup_testing_defaults(environ)
    seen = {}

    def start_response(status, headers, exc_info=None):
        seen.update(status=int(status.split()[0]), headers=headers)

    response = app(environ, start_response)
    body = b"".join(response)
    if hasattr(response, "close"):
        response.close()
    return seen["status"], seen["headers"], body


def main():
    app = load_app()
    failed = False
    for path, expected in CHECKS:
        status, headers, body = get(app, path)
        ok = status == expected
        if path.endswith("csrf"):
            cookies = [v for k, v in headers if k.lower() == "set-cookie"]
            ok = ok and any(
                c.strip().startswith("csrftoken=") and "Secure" in c for c in cookies
            )
        if path.endswith("openapi.json") and status == 200:
            ok = ok and any(p.startswith("/api/v1/") for p in json.loads(body)["paths"])
        failed = failed or not ok
        print(f"{'ok   ' if ok else 'FALLA'} {path} → {status} (esperado {expected})")
    sys.exit(failed)


if __name__ == "__main__":
    main()
