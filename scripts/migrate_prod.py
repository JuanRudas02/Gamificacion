"""Crea o actualiza las tablas de producción. Se usa con `make migrate-prod`.

Acepta cualquiera de las dos cadenas del pooler de Supabase: migrar exige la de sesión (5432), que
sólo cambia en el puerto. Nunca muestra la contraseña.
"""

import base64
import os
import re
import subprocess
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import quote, unquote

SERVER = Path(__file__).resolve().parent.parent / "apps" / "server"
SHAPE = re.compile(
    r"postgres(?:ql)?://(?P<user>[^:/@]+):(?P<password>.*)@(?P<host>[^@/:]+):(?P<port>\d+)"
    r"/(?P<name>[^?/]+)(?:\?.*)?"
)
EXAMPLE = "postgresql://postgres.REFERENCIA:CONTRASEÑA@SERVIDOR.pooler.supabase.com:6543/postgres"


def session_url(raw: str) -> str:
    """La cadena lista para migrar. Lanza ValueError con lo que hay que corregir."""
    text = raw.strip().removeprefix("DATABASE_URL=").strip().strip("\"'").strip()
    if not text:
        raise ValueError("No llegó nada. Copia la cadena y pégala de nuevo.")
    if text.startswith("http"):
        raise ValueError(
            "Eso es una dirección web. Falta la cadena de Connect, en Supabase."
        )
    if not text.startswith("postgres"):
        raise ValueError(
            "Falta el comienzo. Pega la cadena completa, no sólo la contraseña."
        )
    match = SHAPE.fullmatch(text)
    if match is None:
        raise ValueError("La cadena está incompleta.")
    password = match["password"]
    if "YOUR-PASSWORD" in password or password in ("CONTRASEÑA", "TU_CLAVE", ""):
        raise ValueError("Falta poner tu contraseña en la cadena.")
    if password.startswith("[") and password.endswith("]"):
        raise ValueError("Quita los corchetes que rodean la contraseña.")
    if "REFERENCIA" in match["user"]:
        raise ValueError("Falta cambiar REFERENCIA por el código de tu proyecto.")
    if match["host"].endswith(".supabase.co"):
        raise ValueError("Esa es la conexión directa. Usa la de Transaction pooler.")
    port = "5432" if match["port"] == "6543" else match["port"]
    # unquote primero: si ya venía codificada, no se codifica dos veces.
    safe = quote(unquote(password), safe="")
    local = match["host"] in ("localhost", "127.0.0.1")
    tail = "" if local else "?sslmode=require"
    return f"postgresql://{match['user']}:{safe}@{match['host']}:{port}/{match['name']}{tail}"


def explain(error: str) -> str:
    known = [
        (
            "password authentication failed",
            "La contraseña no es la de este proyecto de Supabase.",
        ),
        (
            "not found",
            "Supabase no reconoce el proyecto: revisa la referencia y el servidor.",
        ),
        (
            "could not translate host",
            "Ese servidor no existe. Cópialo de Connect, en Supabase.",
        ),
        (
            "nodename nor servname",
            "Ese servidor no existe. Cópialo de Connect, en Supabase.",
        ),
        ("resolve host", "Ese servidor no existe. Cópialo de Connect, en Supabase."),
        (
            "timeout",
            "Supabase no respondió. Revisa tu internet o si el proyecto está pausado.",
        ),
    ]
    return next((text for sign, text in known if sign in error.lower()), error.strip())


def main() -> int:
    raw = os.environ.get("MIGRATE_DATABASE_URL") or getpass(
        "Pega la cadena de Supabase, la misma de Vercel sirve (no se ve al pegar) y Enter: "
    )
    try:
        url = session_url(raw)
    except ValueError as error:
        print(f"\n{error}\nDebe verse así:\n  {EXAMPLE}")
        return 1

    import psycopg

    try:
        psycopg.connect(url, connect_timeout=10).close()
    except psycopg.Error as error:
        print(f"\nNo se pudo entrar a la base. {explain(str(error))}")
        return 1
    print("Conexión correcta. Esto es lo que se va a crear:\n", flush=True)

    env = {k: v for k, v in os.environ.items() if k != "DEBUG"}
    # Django exige estos secretos para arrancar; al migrar no cifran ni firman nada.
    env |= {
        "DATABASE_URL": url,
        "SECRET_KEY": "solo-migrar",
        "CRON_SECRET": "solo-migrar",
        "ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
    }
    migrate = [sys.executable, "manage.py", "migrate"]
    if subprocess.run(
        [*migrate, "--plan"], cwd=SERVER, env=env, check=False
    ).returncode:
        return 1
    if input("\n¿Aplicar estos cambios? Escribe si: ").strip().lower() not in (
        "si",
        "sí",
    ):
        print("No se aplicó nada.")
        return 1
    code = subprocess.run(
        [*migrate, "--noinput"], cwd=SERVER, env=env, check=False
    ).returncode
    print(
        "\nListo: la base está preparada."
        if code == 0
        else "\nNo terminó. Revisa el error."
    )
    return code


if __name__ == "__main__":
    sys.exit(main())
