import time

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from integrations import telegram


class Command(BaseCommand):
    help = "Sólo desarrollo: atiende el bot sin dominio público, preguntando a Telegram."

    def handle(self, **_):
        if not telegram.enabled():
            raise CommandError("Falta TELEGRAM_BOT_TOKEN")
        try:
            username = telegram.bot_username()
            if telegram.call("getWebhookInfo").get("url"):
                raise CommandError("Ese bot ya atiende un sitio publicado. Crea otro para probar.")
        except telegram.TelegramError as exc:
            raise CommandError(f"Telegram respondió: {exc}") from None
        self.stdout.write(f"Bot @{username} escuchando")
        offset = 0
        while True:
            try:
                query = {"offset": offset, "timeout": 25, "allowed_updates": ["message"]}
                for update in telegram.call("getUpdates", query, timeout=35):
                    offset = update["update_id"] + 1
                    close_old_connections()
                    if reply := telegram.handle_update(update):
                        telegram.call(reply.pop("method"), reply)
            except telegram.TelegramError as exc:
                self.stderr.write(f"Telegram: {exc}")
                time.sleep(3)
