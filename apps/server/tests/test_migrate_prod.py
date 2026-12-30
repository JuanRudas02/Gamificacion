"""La cadena que la gente pega: se corrige lo obvio y se explica lo demás."""

import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[3] / "scripts" / "migrate_prod.py"
spec = importlib.util.spec_from_file_location("migrate_prod", PATH)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

HOST = "aws-1-us-east-1.pooler.supabase.com"
GOOD = f"postgresql://postgres.abc:Clave9@{HOST}:5432/postgres?sslmode=require"


@pytest.mark.parametrize(
    "raw",
    [
        GOOD,
        f"  'postgres://postgres.abc:Clave9@{HOST}:6543/postgres' ",
        f"DATABASE_URL=postgresql://postgres.abc:Clave9@{HOST}:6543/postgres?pgbouncer=true",
    ],
)
def test_accepts_what_people_paste(raw):
    assert script.session_url(raw) == GOOD


@pytest.mark.parametrize("password", ["a+b/c=@x", "a%2Bb%2Fc%3D%40x"])
def test_symbols_are_encoded_once(password):
    url = script.session_url(f"postgresql://postgres.abc:{password}@{HOST}:6543/postgres")
    assert ":a%2Bb%2Fc%3D%40x@" in url


@pytest.mark.parametrize(
    ("raw", "hint"),
    [
        ("", "No llegó nada"),
        ("Clave9", "no sólo la contraseña"),
        ("https://abc.supabase.co", "dirección web"),
        (f"postgresql://postgres.abc:[YOUR-PASSWORD]@{HOST}:6543/postgres", "Falta poner"),
        (f"postgresql://postgres.abc:[Clave9]@{HOST}:6543/postgres", "corchetes"),
        (f"postgresql://postgres.REFERENCIA:Clave9@{HOST}:6543/postgres", "REFERENCIA"),
        ("postgresql://postgres:Clave9@db.abc.supabase.co:5432/postgres", "conexión directa"),
        (f"postgresql://postgres.abc:Clave9@{HOST}", "incompleta"),
    ],
)
def test_explains_what_is_missing(raw, hint):
    with pytest.raises(ValueError, match=hint) as error:
        script.session_url(raw)
    assert "Clave9" not in str(error.value)
