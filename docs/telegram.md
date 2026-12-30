# Avisos por Telegram

Cada vendedor recibe en su celular lo que gana. Un solo bot atiende a todas las empresas que usan Racha: se crea una vez.

## Crear el bot (unos minutos, gratis)

1. En Telegram abre **@BotFather** (tiene marca de verificación) y escribe `/newbot`.
2. Ponle nombre, por ejemplo *Racha*, y un usuario que termine en `bot`.
3. Copia el token. **Es una contraseña**: quien lo tenga controla el bot. No lo pegues en un chat ni en el repositorio.
   Si se filtra, `/revoke` en @BotFather entrega otro.

## Probar en tu computador

Usa un bot distinto al de producción. Crea el archivo `.env.local` en la raíz (git lo ignora):

```
TELEGRAM_BOT_TOKEN=el-token
```

Ejecuta `make dev`, entra a Racha y en *Inicio* toca **Conectar Telegram**.

## Activarlo en producción

1. Agrega `TELEGRAM_BOT_TOKEN` en Vercel, entorno **Production**, y publica de nuevo.
2. Ejecuta `make telegram`: pide el token y el dominio. Repítelo sólo si cambia alguno de los dos.

## Qué recibe cada persona

| Cuándo | Qué |
|---|---|
| En el acto | Venta ganada, lámina, nivel, misión (también la de equipo), puntos que le suma su líder y canje entregado o rechazado |
| Cada mañana | Puntos y actividades de ayer, racha y puesto de la semana. Si no tuvo puntos, no se le escribe |

Llamadas, correos y reuniones no avisan una por una: van en el resumen. Lo que pasa en una misma jugada llega en un solo
mensaje. No se avisa de actividad de hace más de 48 horas, para que conectar un CRM no llene el celular de mensajes.

Comandos: `/puntos` (cómo vas) y `/parar` (dejar de recibir). También se desconecta desde *Inicio*.

## Límites

- La persona debe tener Telegram y tocar **Iniciar** una vez. El enlace es personal, sirve una vez y vence en 30 minutos.
- Con HubSpot y Pipedrive, el aviso sale cuando Racha sincroniza; con enlaces y API, apenas llega el evento.
- El resumen sale cuando corre el cron: con el diario de Vercel Hobby, entre 8 y 9 a. m. en Bogotá. Sólo se envía si allí son
  entre las 7 a. m. y las 9 p. m.
- Si Telegram falla, el aviso se reintenta con el siguiente o con el cron, y se descarta a las 24 horas.
- Racha guarda sólo el número del chat. No recibe el teléfono de la persona.
