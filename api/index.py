"""Entrada de Vercel: expone Django (apps/server) como función WSGI para todo /api/*.

vercel.json reescribe /api/* hacia aquí y conserva la ruta original, así que las rutas
de Django llevan el prefijo /api. No añadas más .py en esta carpeta: cada uno se
convertiría en una función aparte.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "apps" / "server"))

from config.wsgi import application

app = application
