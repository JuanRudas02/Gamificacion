# Racha

Convierte la actividad del CRM en un juego que el equipo comercial quiere jugar: puntos al instante, ranking,
misiones, álbum de láminas y premios reales. El vendedor no llena nada nuevo.

## Empezar

Necesitas Python 3.12 y Node 22. No hace falta base de datos: en local usa SQLite.

```bash
make setup   # dependencias y base local
make dev     # web en http://localhost:5173, API en http://localhost:8000
```

Desde la portada puedes crear una cuenta o abrir la demo con datos ficticios.

| Comando | Qué hace |
|---|---|
| `make test` | pruebas de web y servidor, en paralelo |
| `make lint` | linters y tipos, en paralelo |
| `make fmt` | formatea el Python |
| `make telegram` | conecta el bot de Telegram con el sitio publicado |
| `make secrets` | genera los secretos de producción |
| `make migrate-prod` | migra la base de producción, con confirmación |

## Cómo está hecho

Un solo proyecto de Vercel, un solo dominio, y Postgres en Supabase.

```
apps/web       React + Vite + Tailwind: el sitio
apps/server    Django + django-ninja: core (cuentas), game (motor), integrations (API pública y CRM)
api/index.py   entrada de Vercel: lleva /api/* a Django
```

## Conectar un CRM

GoHighLevel, n8n, Zapier y Make se conectan pegando un enlace, sin programar: [guía](docs/integraciones.md).

La API pública acepta eventos de cualquier CRM con una llave (`X-API-Key`). La documentación interactiva está en
`/api/v1/docs` y la especificación OpenAPI en `/api/v1/openapi.json`. También hay conexión directa con HubSpot y Pipedrive.

## Documentación

- Guía de uso para clientes: en la propia web, `/guia` (texto en `apps/web/src/pages/public/guide-content.ts`).
- [Contrato de producto y técnica](docs/contrato.md): qué hace Racha y cómo se comporta. Es la fuente de verdad.
- [Avisos por Telegram](docs/telegram.md): crear el bot y conectarlo.
- [Publicar en Vercel y Supabase](docs/despliegue.md): paso a paso, y qué hacer si algo falla.
