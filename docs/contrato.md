# Racha — contrato de producto y técnica

Fuente única de verdad. Si el código y este documento difieren, se corrige uno de los dos en el mismo cambio.

## 1. Producto

**Racha convierte la actividad del CRM en un juego que el equipo comercial quiere jugar.**
El CRM ya sabe quién llamó, quién agendó y quién cerró. Racha lo escucha, reparte puntos solo,
y los convierte en ranking, misiones, un álbum de láminas y premios reales. El vendedor no llena nada nuevo.

- **Compra:** gerencia comercial de empresas de LatAm con 10 a 200 vendedores y un CRM que el equipo usa a medias.
- **Usa a diario:** el vendedor (celular) y el líder (escritorio y TV de la sala).
- **Dolor:** el CRM se llena tarde y mal; el líder se entera a fin de mes; los incentivos viven en un Excel.
- **Momento mágico:** se cierra un negocio en el CRM y la TV de la oficina lo celebra con nombre y monto.

**Vocabulario:** puntos (XP: definen nivel y ranking, no se gastan) · monedas (se canjean; cada punto ganado da una moneda) ·
racha (días hábiles seguidos con actividad) · misión · lámina (insignia) · álbum · premio · Arena (pantalla de TV).
Tuteo neutro latinoamericano. Frases cortas, sin jerga ni signos de exclamación en serie.

**Fuera del MVP:** pagos, envío de correos (las invitaciones son enlaces que se copian), app nativa, SSO, multi-idioma.
No se inventan clientes, testimonios ni cifras de resultados en ninguna pantalla ni documento.

## 2. Arquitectura

Un solo proyecto de Vercel, un solo dominio: el sitio estático de `apps/web` y Django (`apps/server`) como función
Python en `/api/*`. Postgres en Supabase. Sin workers: lo asíncrono es un cron de Vercel sobre `/api/cron/tick`.

```
api/index.py            entrada WSGI para Vercel (añade apps/server al path)
apps/server/config      settings, urls, wsgi
apps/server/core        organizaciones, personas, sesión, invitaciones   (/api/auth, /api/org, /api/members, /api/teams)
apps/server/game        motor, ranking, misiones, láminas, premios, demo (/api/game, /api/admin)
apps/server/integrations  API pública, llaves, CRM, webhooks, cron        (/api/v1, /api/integrations, /api/cron)
apps/web                React 18 + Vite + Tailwind + shadcn/ui
```

- Django 5.2 + django-ninja. App interna: `NinjaAPI` en `/api/` con sesión de Django (cookie HttpOnly) + CSRF (cabecera `X-CSRFToken`).
  API pública: segundo `NinjaAPI` en `/api/v1/` con cabecera `X-API-Key`, documentación en `/api/v1/docs` y `/api/v1/openapi.json`.
- Toda consulta parte de `request.auth` (un `Member`); jamás se acepta un `org_id` del cliente. Ids de otra organización → 404.
- Variables: `SECRET_KEY`, `DATABASE_URL`, `ALLOWED_HOSTS`, `ENCRYPTION_KEY` (Fernet), `CRON_SECRET`, `DEMO_ENABLED`, `DEBUG`; opcional `TELEGRAM_BOT_TOKEN`.
  Sin `DEBUG` no hay valores por defecto inseguros: si falta un secreto, el arranque falla con un mensaje claro.
- Supabase: pooler de transacciones (puerto 6543) en Vercel → `conn_max_age=0`, `DISABLE_SERVER_SIDE_CURSORS`, `prepare_threshold=None`.
  Supabase publica el esquema `public` por PostgREST: tras migrar se activa RLS en todas las tablas (sin políticas = nadie entra por ahí).
- Cambiar el correo de una persona o desactivarla anula sus enlaces de invitación abiertos.
- Errores: `{"detail": "mensaje en español para la persona"}`.

## 3. Motor (`game/engine.py`)

```python
ingest_event(org, *, type, source, external_id, player_email="", member=None, title="",
             amount=None, occurred_at=None, payload=None) -> EventResult   # dataclass = EventResult de types.ts
award(member, *, kind, points, reason, occurred_at=None, event=None, rule=None)   # xp y coins
redeem(member, reward) -> Redemption ; resolve_redemption(redemption, by, status)
level_for(xp) -> Level
```

- Transaccional, con `select_for_update` sobre el `Member`. Repetir el mismo `external_id` no suma otra vez (`duplicate=True`), tampoco en concurrencia.
- Orden: guardar evento → reglas → racha → láminas → misiones. Los premios de láminas y misiones no disparan reglas, pero sí cuentan como XP.
- Topes diarios y rachas se calculan en la zona horaria de la organización. Los fines de semana no rompen la racha.
- Eventos de más de 30 días o futuros: 422. Un evento atrasado suma puntos en su fecha, y no rompe la racha.
- Misión de equipo cumplida: premia a cada integrante activo del equipo, una sola vez.
- Niveles: 1 Novato 0 · 2 Prospecto 500 · 3 Cazador 1.500 · 4 Negociador 3.500 · 5 Cerrador 7.000 · 6 Estratega 12.000 · 7 Maestro 20.000 · 8 Leyenda 35.000.
- Al confirmar la transacción (`transaction.on_commit`) llama `integrations.webhooks.dispatch(org, topic, data)`
  con topics `points.awarded`, `badge.earned`, `level.up`, `challenge.completed`, `reward.redeemed`. Un fallo del webhook nunca afecta los puntos.

**Tipos de evento sugeridos:** `call.logged`, `email.sent`, `meeting.booked`, `meeting.held`, `lead.created`, `proposal.sent`, `deal.won`.
Se acepta cualquier `^[a-z0-9_]+(\.[a-z0-9_]+)+$`.

Al crear una organización, `game/defaults.py: install_defaults(org)` instala reglas, 12 láminas, 3 misiones y 5 premios razonables.
`game/demo.py: create_demo_org()` crea equipo ficticio (12 personas, 3 equipos) con 30 días de actividad creíble.

## 4. API interna (`/api`, tipos en `apps/web/src/lib/api/types.ts`)

Roles: **P** cualquiera con sesión · **M** manager u owner · **O** sólo owner.

| Método y ruta | Rol | Entrada → salida |
|---|---|---|
| GET `/auth/csrf` | – | → 204 y cookie `csrftoken` |
| POST `/auth/signup` | – | `{company, name, email, password}` → `Me` |
| POST `/auth/login` | – | `{email, password}` → `Me` |
| POST `/auth/logout` | P | → 204 |
| POST `/auth/demo` | – | → `Me` (organización demo propia de 24 h; 404 si `DEMO_ENABLED` es falso; 503 con 60 demos vivas) |
| GET `/auth/me` | P | → `Me` o 401 |
| GET `/auth/invite/{token}` | – | → `{org_name, name, email, is_reset}` (`is_reset`: ya tiene cuenta, el enlace es para poner contraseña nueva) |
| POST `/auth/invite/{token}` | – | `{password}` → `Me` (al restablecer, cierra sus otras sesiones) |
| PATCH `/org` | O | `{name?, timezone?, currency?}` → `Org` |
| GET/POST `/teams`, PATCH/DELETE `/teams/{id}` | P leer, M | `{name, color}` → `Team` |
| GET/POST `/members`, PATCH `/members/{id}` | M | `{name, email, role, team_id}` (+`is_active` al editar) → `MemberRow`. Al guardar puntúa sus eventos `unmatched` de los últimos 30 días (máx. 500 u 8 s por petición) |
| POST `/members/{id}/invite` | M | → `{url, expires_at}` (invalida los anteriores; 7 días). Con cuenta: restablece la contraseña, 24 h; 409 si es la propia o si la cuenta pertenece también a otra organización; a una dueña sólo la toca otra dueña |
| GET `/game/dashboard` | P | → `Dashboard` |
| GET `/game/leaderboard?period=&team_id=` | P | → `LeaderboardRow[]` |
| GET `/game/leaderboard/teams?period=` | P | → `TeamLeaderboardRow[]` |
| GET `/game/feed?after=&limit=` | P | → `FeedItem[]` nuevos primero; `after` = ISO de creación |
| GET `/game/challenges` | P | → `Challenge[]` |
| GET `/game/badges` | P | → `Badge[]` |
| GET `/game/rewards` | P | → `Reward[]` |
| POST `/game/rewards/{id}/redeem` | P | → `Redemption` (409 sin monedas o sin stock) |
| GET `/game/redemptions` | P | → `Redemption[]` propias |
| POST/PATCH/DELETE `/admin/{rules,challenges,badges,rewards}[/{id}]`, GET `/admin/rules`, GET `/admin/rewards` | M | cuerpo = campos editables del tipo |
| GET `/admin/redemptions?status=` · POST `/admin/redemptions/{id}/{deliver,reject}` | M | → `Redemption` |
| GET `/admin/events?status=&limit=` | M | → `EventRow[]` |
| POST `/admin/events` | M | `{member_id, type, title?, amount?}` → `EventResult` (registro manual) |
| POST `/admin/members/{id}/adjust` | M | `{points, reason}` → `MemberRow` (puede ser negativo, sin bajar de 0) |
| GET `/admin/insights` | M | → `Insights` |
| GET/POST `/integrations/keys`, DELETE `/integrations/keys/{id}` | O | POST `{name}` → `ApiKey & {key}` una única vez |
| GET `/integrations/crm` | M | → `CrmConnection[]` (siempre ambos proveedores) |
| PUT/DELETE `/integrations/crm/{provider}` | O | `{token}` → valida contra el CRM y guarda cifrado |
| POST `/integrations/crm/{provider}/sync` | M | → `{imported, scored, unmatched}` |
| POST `/integrations/crm/refresh` | P | → `{synced: boolean}`: sincroniza las conexiones con más de 60 s sin hacerlo; un solo proceso a la vez. La Arena lo llama cada 60 s |
| GET `/integrations/hooks` | M | → `InboundHook[]` (siempre las 5 herramientas; `path` sólo para O) |
| POST/DELETE `/integrations/hooks/{provider}` | O | `gohighlevel`, `n8n`, `zapier`, `make`, `webhook`. POST → `InboundHook`; si ya existía, cambia el enlace |
| GET/POST `/integrations/webhooks`, DELETE `/integrations/webhooks/{id}`, POST `…/{id}/test` | O | POST `{url}` → `Webhook & {secret}` |

**API pública** (`/api/v1`, `X-API-Key`): POST `/events` `{external_id, type, player_email, title?, amount?, occurred_at?, data?}` → `EventResult`;
POST `/events/batch` (máx. 100, resultado por ítem); GET `/players`, GET `/players/{email}`, POST `/players` (crea o actualiza por correo);
GET `/leaderboard?period=`. Sin llave, porque el enlace es la credencial: POST `/hooks/{token}[/{tipo}]` (JSON o formulario;
campos en [integraciones.md](integraciones.md); un `email` suelto nunca se toma como el del vendedor). Webhooks firmados: `X-Racha-Signature: t=<unix>,v1=<hmac_sha256(secret, "t.body")>`.
**Frescura:** por la API o un enlace, un evento puntúa en el acto; desde HubSpot y Pipedrive, en torno a un minuto con la Arena abierta y, si no, en el siguiente cron
(diario en Vercel Hobby; más frecuente en Pro) o con el botón de sincronizar. No se promete "al instante" para el CRM.
**Telegram** (`/api/telegram`, sólo si hay `TELEGRAM_BOT_TOKEN`): GET/POST/DELETE `/link` (P) → `{available, connected}` · `{url, expires_at}`
(un solo uso, 30 min) · 204. POST `/webhook` lo llama Telegram con su cabecera secreta. Un mensaje por persona y jugada, sólo por
venta, lámina, nivel, misión, ajuste a favor y canje resuelto; nada de hechos de más de 48 h. Entre 7 a. m. y 9 p. m. locales, un resumen de ayer
si hubo puntos. Un fallo de Telegram nunca afecta los puntos. Detalle en [telegram.md](telegram.md).
**Cron:** GET `/api/cron/tick` con `Authorization: Bearer $CRON_SECRET`: sincroniza CRM, reintenta avisos, envía el resumen de Telegram, borra demos de más de 24 h.

## 5. Marca

La metáfora es **el álbum de láminas y el marcador del estadio**: colección, camiseta, tablero. No es un videojuego de neón.

| Token (HSL en `index.css`) | Hex | Uso |
|---|---|---|
| `background` | `#F1F5F4` | fondo |
| `card` | `#FFFFFF` | superficies |
| `foreground` | `#0B2B2E` | texto |
| `muted-foreground` | `#4F6B6C` | texto secundario |
| `border` | `#D3DEDC` | líneas |
| `primary` | `#0A4D52` petróleo | acciones, texto blanco encima |
| `mango` | `#FFC21A` | puntos, monedas, primer lugar; siempre con texto `foreground` |
| `coral` | `#F4502A` | racha y urgencia; no para texto pequeño |
| `success` / `destructive` | `#12875A` / `#C22B2B` | estados |

- **Tipografía:** Barlow (interfaz) y Barlow Condensed 600/700 (títulos y cifras, como dorsal de camiseta), vía `@fontsource`. Cifras `tabular-nums`.
- **Láminas:** formato vertical de cromo, marco blanco, número, nombre abajo; las no ganadas son la silueta del hueco en el álbum, no un gris apagado. Rareza por material: común petróleo, rara mango, legendaria con brillo holográfico.
- **Evitar:** degradados morados, vidrio, resplandores, emojis como iconos, tarjetas dentro de tarjetas, mayúsculas espaciadas sobre cada título.
- Un único tema claro en la app; la Arena es petróleo oscuro. Contraste AA, foco visible, `prefers-reduced-motion`, móvil desde 360 px.
- Los estados vacíos y de error dicen qué pasó y qué hacer.

**Rutas web:** `/` landing · `/entrar` · `/crear` · `/invitacion/:token` · `/guia` (pública; `?para=direccion|lider|vendedor`) · `/app` inicio · `/app/ranking` · `/app/misiones` · `/app/album` ·
`/app/premios` · `/app/arena` (pantalla completa) · `/app/admin` resumen · `/app/admin/reglas` · `/app/admin/juego` (misiones, láminas, premios, canjes) ·
`/app/admin/equipo` · `/app/admin/integraciones`.
