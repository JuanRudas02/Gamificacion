# Publicar Racha en Vercel y Supabase

Al terminar tendrás un solo sitio: la web y la API en el mismo dominio de Vercel, y los datos en Supabase.
Necesitas una cuenta de GitHub con este repositorio, una de Vercel y una de Supabase.
Sigue el orden: **base de datos → migrar → Vercel**. Si publicas antes de migrar, la web abre pero no deja entrar.

> Guarda las claves en un gestor de contraseñas. No las pegues en el repositorio, en un chat ni en un documento.

## 1. Crear la base en Supabase

1. En <https://supabase.com/dashboard> elige **New project**.
   **Crea uno nuevo aunque ya tengas otro**: Racha crea sus propias tablas y activa la seguridad por filas en
   *todas* las tablas del esquema `public`, lo que dejaría sin acceso a otro producto que viva ahí.
2. Región: **East US (North Virginia)**. Es la misma donde corre la función de Vercel (`iad1` en `vercel.json`);
   si eliges otra, cada consulta viaja de más y todo se siente lento.
3. Contraseña de la base: genera una larga **sólo con letras y números**, así no hay que codificar símbolos. Guárdala.
4. Cuando el proyecto esté listo, pulsa **Connect** y copia dos cadenas. Cambia `[YOUR-PASSWORD]` por tu contraseña
   y agrega `?sslmode=require` al final de cada una:

| Cuál | Puerto | Para qué |
|---|---|---|
| **Transaction pooler** | 6543 | la aplicación en Vercel (`DATABASE_URL`) |
| **Session pooler** | 5432 | sólo migrar (`MIGRATE_DATABASE_URL`) |

No uses la *Direct connection*: va por IPv6 y ni GitHub Actions ni muchas redes de oficina llegan a ella.

## 2. Crear las tablas (migrar)

Las migraciones **no** corren al publicar, a propósito: cada rama genera una vista previa y una de ellas podría
cambiar la base de producción sin que nadie lo decida. Usa una de estas dos formas.

**Desde GitHub (recomendada)**

1. En el repositorio: **Settings → Environments → New environment**, llámalo `production`.
2. Dentro, **Add environment secret**: nombre `MIGRATE_DATABASE_URL`, valor la cadena del *Session pooler* (5432).
3. **Actions → Migrar base de producción → Run workflow** con `ver`. Lista lo que se va a crear, sin tocar nada.
4. Repite con `aplicar`. El botón aparece cuando el workflow ya está en la rama principal.

**Desde tu computador** (requiere `make setup` una vez)

```bash
make migrate-prod
```

Pide la cadena sin mostrarla (sirve cualquiera de las dos), comprueba la conexión, enseña el plan y sólo aplica si escribes `si`.

## 3. Publicar en Vercel

1. Genera los tres secretos con `make secrets`, o con los comandos que están en [`.env.example`](../.env.example).
2. En <https://vercel.com/new> importa el repositorio. **No cambies nada** de la configuración de compilación:
   el directorio raíz es el del repositorio y `vercel.json` ya trae el resto, incluido el framework.
3. En **Environment Variables** agrega, para el entorno **Production**:

| Variable | Valor |
|---|---|
| `SECRET_KEY` | de `make secrets` |
| `ENCRYPTION_KEY` | de `make secrets`. Si se pierde, hay que volver a conectar los CRM |
| `CRON_SECRET` | de `make secrets` |
| `DATABASE_URL` | cadena del *Transaction pooler* (**6543**) con `?sslmode=require` |
| `DEMO_ENABLED` | `true` para ofrecer la demo pública; `false` para ocultarla |
| `TELEGRAM_BOT_TOKEN` | opcional, para los avisos al celular: ver [Telegram](telegram.md) |
| `ALLOWED_HOSTS` | sólo si usas dominio propio: `racha.tuempresa.com` (sin `https://`) |

   No crees `DEBUG` en producción.
4. Pulsa **Deploy**.
5. En **Environment Variables**, confirma que esté marcado **Enable access to System Environment Variables**.
   Racha lo usa para reconocer su dominio `*.vercel.app`. Si lo acabas de marcar, haz **Redeploy**.

**Vistas previas.** Con las variables sólo en Production, las vistas previas muestran la web pero la API responde
error. Es lo seguro. Si las quieres completas, crea otro proyecto de Supabase, mígralo y pon sus variables en el
entorno **Preview**; nunca la base de producción.

**Plan.** El proyecto cabe técnicamente en Hobby (gratis), pero Vercel lo reserva para uso personal y no comercial.
Para vender Racha o usarla en una empresa necesitas Pro. En Supabase, los proyectos gratuitos se pausan tras cerca
de una semana sin actividad.

## 4. Verificar

Cambia el dominio por el tuyo:

- `https://TU-DOMINIO/` muestra la portada, y `https://TU-DOMINIO/app/ranking` recarga sin error 404.
- `https://TU-DOMINIO/api/auth/me` responde **401**: la API vive y pide sesión.
- `https://TU-DOMINIO/api/v1/docs` muestra la documentación de la API pública.
- Crea una cuenta en `/crear` y entra. Con eso queda probada la base.
- El cron, desde la terminal (debe responder 200):

```bash
curl -i -H "Authorization: Bearer TU_CRON_SECRET" https://TU-DOMINIO/api/cron/tick
```

## 5. Tareas automáticas (cron)

`/api/cron/tick` sincroniza el CRM, reintenta avisos, envía el resumen de Telegram y borra demos vencidas. En `vercel.json` corre **una vez al día**
(13:00 UTC, 8 a. m. en Bogotá) porque Hobby no admite más: con una frecuencia mayor, el despliegue falla.
Los eventos de la API pública y el botón de sincronizar **no** dependen del cron: suman al
instante. Además, mientras la Arena esté abierta en la TV, ella misma pide lo nuevo del CRM cada minuto.

Con la Arena cerrada, una vez al día es poco. Dos formas de aumentar la frecuencia:

**A. Con Vercel Pro:** cambia `schedule` en `vercel.json` a `*/5 * * * *` (cada 5 minutos) y publica.

**B. Sin cambiar de plan, con Supabase:** en **Database → Extensions** activa `pg_cron` y `pg_net`. Luego, en el
**SQL Editor**, con tu dominio y tu `CRON_SECRET`:

```sql
select vault.create_secret('TU_CRON_SECRET', 'racha_cron_secret');

select cron.schedule('racha-tick', '*/10 * * * *', $$
  select net.http_get(
    url := 'https://TU-DOMINIO/api/cron/tick',
    headers := jsonb_build_object('Authorization', 'Bearer ' ||
      (select decrypted_secret from vault.decrypted_secrets where name = 'racha_cron_secret')),
    timeout_milliseconds := 60000
  );
$$);
```

Resultados recientes: `select status_code, created from net._http_response order by created desc limit 5;`
Para detenerlo: `select cron.unschedule('racha-tick');`

## 6. Publicar cambios después

Fusionar a la rama principal publica solo. Si el cambio trae migraciones:

1. Ejecuta el workflow **Migrar** sobre la rama del cambio (selector *Use workflow from*), primero `ver` y luego `aplicar`.
2. Después fusiona.

Así la base ya está lista cuando llega el código nuevo. Mientras tanto sigue corriendo el código anterior, por eso una
migración sólo debe **agregar**; borrar o renombrar columnas va en un cambio posterior, cuando nadie las use.

## 7. Si algo falla

El detalle del error está en Vercel → tu proyecto → **Logs** (en Hobby se conservan una hora).

| Qué ves | Causa probable | Qué hacer |
|---|---|---|
| Toda la API da 500 y el log dice `Falta la variable de entorno …` | Falta esa variable en Production | Agrégala y haz **Redeploy**: los cambios de variables no se aplican solos |
| `relation "…" does not exist` | No se migró | Paso 2 con `aplicar` |
| `password authentication failed` | Contraseña mal copiada o con símbolos sin codificar | Cámbiala en Supabase por una de letras y números; actualiza las dos cadenas |
| `invalid connection option "pgbouncer"` | La cadena trae `pgbouncer=true` | Quítalo; deja sólo `?sslmode=require` |
| `Invalid HTTP_HOST header` / 400 en la API | Dominio no reconocido | Agrégalo a `ALLOWED_HOSTS` o revisa el punto 3.5 |
| 403 al entrar o guardar | Verificación CSRF: dominio distinto al configurado | Igual que el anterior; luego recarga la página |
| Todo funcionaba y ahora la base no responde | Supabase pausó el proyecto gratuito | Reactívalo desde su panel |
| El despliegue falla con `Hobby accounts are limited to daily cron jobs` | Se cambió la frecuencia en Hobby | Vuelve a `0 13 * * *` y usa la opción B |
| El cron responde 401 | `CRON_SECRET` cambió sin volver a publicar, o tiene espacios | Corrígelo y haz **Redeploy** |
| El workflow de migrar no llega a la base | Se usó la *Direct connection* | Usa la del *Session pooler* (5432) |

**Volver atrás:** Vercel → **Deployments** → el último que funcionaba → **Instant Rollback**. Eso devuelve el código,
no la base; como las migraciones sólo agregan, la versión anterior sigue funcionando con ella.
