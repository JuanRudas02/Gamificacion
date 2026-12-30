# Conectar tu CRM con Racha

Hay tres caminos. Elige el primero que aplique:

1. **GoHighLevel, n8n, Zapier o Make:** creas un enlace en *Administración → Integraciones → Conexión rápida* y lo pegas.
   Sirve también para Kommo, Clientify, Zoho, Siigo, Alegra o Google Sheets, si tu herramienta se conecta con ellos.
2. **HubSpot o Pipedrive:** pega un token en la pestaña *CRM*. No hay que programar.
3. **Desarrollo propio:** la API pública. Referencia interactiva en `https://TU-DOMINIO/api/v1/docs`.

En todos los casos, la persona se reconoce por su **correo**: el del dueño del negocio en el CRM debe ser
el mismo que tiene en Racha. Si no coincide, el evento se guarda como `unmatched` y no da puntos. Al crear a
la persona (o corregirle el correo) Racha puntúa, en su fecha, sus eventos `unmatched` de los últimos 30 días.
Son hasta 500 por vez; si quedan más, vuelve a guardar a la persona para continuar.

## Conexión rápida: GoHighLevel, n8n, Zapier y Make

Cada herramienta tiene un enlace secreto y el tipo de actividad va al final:
`https://TU-DOMINIO/api/v1/hooks/rh_.../deal.won`. No lleva llaves ni cabeceras. La tarjeta muestra si lo último
que llegó entró bien o qué le faltó. Suma apenas se recibe.

| Campo | También se acepta | Notas |
|---|---|---|
| `vendedor` | `player_email`, `owner_email`, `user.email` | Obligatorio. Un `email` suelto se ignora: suele ser el del cliente |
| `id` | `external_id`, `opportunity_id` | Obligatorio en `deal.won`. Sin él, en las demás, los mismos datos cuentan una vez al día |
| `titulo` | `title`, `opportunity_name` | Opcional |
| `monto` | `amount`, `valor`, `lead_value` | Opcional. Entiende `$ 12.500.000` |
| `fecha` | `occurred_at` | Opcional, ISO 8601. Por defecto, ahora |

- **GoHighLevel:** flujo con la oportunidad en «Won» → acción *Webhook* (POST) → pega el enlace. En *Custom Data* agrega
  `vendedor` con el correo del usuario asignado. Si la oportunidad llega con otro estado, Racha la rechaza. Un flujo por actividad.
- **n8n:** la pantalla copia un nodo armado; pégalo en el lienzo y ajusta los campos.
- **Zapier:** *Webhooks by Zapier → POST*, tipo `json`. Requiere un plan de pago de Zapier.
- **Make:** *HTTP → Make a request*, POST con cuerpo JSON.

Quien tenga el enlace puede registrar actividad, y queda en los registros del servidor y de la herramienta. No puede leer
nada. Si se filtra, usa *Cambiar enlace*: el anterior muere de inmediato. De los datos recibidos sólo se guardan los campos
de la tabla, no los del cliente final.

Conecta cada negocio por un solo camino: si llega por dos herramientas distintas, suma dos veces.

## HubSpot

Crea una app privada con estos permisos de lectura y copia su token:
`crm.objects.deals.read`, `crm.objects.contacts.read` (llamadas y reuniones) y `crm.objects.owners.read`.
Al conectar, Racha comprueba el token y cada permiso.

| Qué se importa | Evento | Fecha que cuenta |
|---|---|---|
| Negocio en una etapa ganada (`hs_is_closed_won`) | `deal.won` | fecha de cierre |
| Llamada terminada o registrada a mano (también sin respuesta u ocupado) | `call.logged` | fecha de la llamada |
| Reunión creada antes de su hora de inicio y no cancelada | `meeting.booked` | cuándo se creó |
| Reunión con resultado «Completada» | `meeting.held` | hora de inicio |

Una reunión sin resultado marcado no cuenta como realizada, aunque ya haya pasado su hora.

**Moneda:** si el negocio está en otra moneda, se usa el monto convertido a la moneda principal de HubSpot.
Esa moneda debe ser la misma de tu organización en Racha.

## Pipedrive

Copia tu token personal en *Preferencias personales → API*. Racha ve lo que ve esa persona: usa una cuenta con
acceso a los negocios de todo el equipo.

| Qué se importa | Evento | Fecha que cuenta |
|---|---|---|
| Negocio ganado | `deal.won` | fecha en que se ganó |
| Actividad `call` hecha | `call.logged` | cuándo se marcó como hecha |
| Actividad `meeting` hecha | `meeting.held` | cuándo se marcó como hecha |
| Actividad `email` hecha | `email.sent` | cuándo se marcó como hecha |

Las tareas y los tipos de actividad personalizados no dan puntos.

**Moneda:** un negocio en una moneda distinta a la de tu organización cuenta como cierre, pero sin monto.

## Qué esperar de la sincronización

- **Desde cuándo:** la primera vez trae sólo los últimos 7 días. Nada anterior da puntos, aunque se edite después.
- **Cada cuánto:** con la Arena abierta, cada minuto. También con *Sincronizar ahora* y con la tarea programada.
  Si hay mucho por traer, se reparte entre varias pasadas.
- **Sin duplicados:** cada registro da puntos una sola vez, aunque cambie muchas veces.
- **Negocios reabiertos:** si un negocio ganado se reabre, se pierde o se borra, **Racha no resta los puntos**. Si hace
  falta, corrígelo con un ajuste manual en *Administración → Equipo*. Si se vuelve a ganar, no suma otra vez.
- **Si algo falla,** Integraciones muestra el motivo. Racha reintenta y continúa donde quedó.

## API pública

Crea una llave en *Administración → Integraciones* (se muestra una sola vez) y envíala en `X-API-Key`.
Úsala sólo desde servidores: quien la tenga puede registrar eventos y editar personas.

```bash
curl -X POST https://TU-DOMINIO/api/v1/events \
  -H "X-API-Key: rk_live_..." \
  -H "Content-Type: application/json" \
  -d '{
    "external_id": "deal-1042-won",
    "type": "deal.won",
    "player_email": "laura@tuempresa.com",
    "title": "Contrato Alpina",
    "amount": 12500000,
    "occurred_at": "2026-12-29T15:04:05-05:00"
  }'
```

`external_id` es el id del hecho en tu sistema. Repetirlo es seguro: responde `duplicate: true` y no suma de nuevo.
`occurred_at` es opcional y admite hasta 30 días atrás.

| Ruta | Para qué |
|---|---|
| `POST /events` | Enviar un evento |
| `POST /events/batch` | Hasta 100: `{"events": [...]}`. Responde 200 y trae `ok` o `error` por cada uno |
| `GET /players`, `GET /players/{email}` | Consultar personas |
| `POST /players` | Crear o actualizar por correo: `{"email", "name", "team", "is_active"}` |
| `GET /leaderboard?period=week` | Ranking: `week`, `month` o `all` |

### Tipos de evento

| Tipo | Cuándo enviarlo |
|---|---|
| `call.logged` | Se registró una llamada |
| `email.sent` | Se envió un correo comercial |
| `meeting.booked` | Se agendó una reunión |
| `meeting.held` | La reunión ocurrió |
| `lead.created` | Entró un prospecto |
| `proposal.sent` | Se envió una propuesta |
| `deal.won` | Se ganó un negocio (incluye `amount`) |

Puedes inventar otros, como `demo.completada`: minúsculas, números y guion bajo, separados por puntos. Un tipo da
puntos cuando existe una regla para él en *Administración → Reglas*.

## Webhooks: Racha avisa a tu sistema

Registra una URL `https://` pública en *Integraciones* (máximo 5) y guarda el secreto `whsec_...`.

| Tema | Cuándo |
|---|---|
| `points.awarded` | Alguien ganó puntos |
| `badge.earned` | Ganó una lámina |
| `level.up` | Subió de nivel |
| `challenge.completed` | Se cumplió una misión |
| `reward.redeemed` | Canjeó un premio |
| `webhook.test` | Presionaste *Probar* |

```json
{"id": "7b0e…", "topic": "level.up", "created_at": "2026-12-29T20:04:05Z", "data": {}}
```

Responde con un código 2xx en menos de 2 segundos y procesa después. Si falla, se reintenta hasta completar 6
intentos con espera creciente. Los reintentos salen cuando corre la tarea programada o cuando se sincroniza un CRM,
así que pueden tardar más. No se siguen redirecciones. Un aviso puede llegar repetido o en desorden: descarta los `id` ya vistos.

### Verificar la firma

`X-Racha-Signature: t=<unix>,v1=<hmac>` es el HMAC-SHA256 de `t + "." + cuerpo` con tu secreto. Usa el cuerpo **tal como
llegó**, antes de interpretarlo como JSON, y rechaza firmas de más de 5 minutos.

```python
import hashlib, hmac, time

def firma_valida(cuerpo: bytes, cabecera: str, secreto: str) -> bool:
    try:
        partes = dict(p.split("=", 1) for p in cabecera.split(","))
        t, v1 = partes["t"], partes["v1"]
        reciente = abs(time.time() - int(t)) <= 300
    except (KeyError, ValueError):
        return False
    esperada = hmac.new(secreto.encode(), t.encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
    return reciente and hmac.compare_digest(esperada.encode(), v1.encode())
```

```js
import crypto from "node:crypto";

// En Express: app.post("/racha", express.raw({ type: "application/json" }), ...) y usa req.body.
export function firmaValida(cuerpo, cabecera, secreto) {
  const { t, v1 } = Object.fromEntries(cabecera.split(",").map((p) => p.split("=", 2)));
  if (!t || !v1 || !(Math.abs(Date.now() / 1000 - Number(t)) <= 300)) return false;
  const esperada = crypto.createHmac("sha256", secreto).update(`${t}.`).update(cuerpo).digest("hex");
  const a = Buffer.from(esperada), b = Buffer.from(v1);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}
```
