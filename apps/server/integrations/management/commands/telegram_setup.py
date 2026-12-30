from django.core.management.base import BaseCommand, CommandError

from integrations import telegram

COMMANDS = [
    {"command": "puntos", "description": "Cómo vas"},
    {"command": "parar", "description": "Dejar de recibir avisos"},
]


class Command(BaseCommand):
    help = "Le dice a Telegram en qué dominio está Racha. Se ejecuta una vez, ya publicada."

    def add_arguments(self, parser):
        parser.add_argument("domain", help="Por ejemplo racha.tuempresa.com")

    def handle(self, *, domain, **_):
        if not telegram.enabled():
            raise CommandError("Falta TELEGRAM_BOT_TOKEN")
        domain = domain.strip().removeprefix("https://").strip("/")
        try:
            username = telegram.bot_username()
            telegram.call(
                "setWebhook",
                {
                    "url": f"https://{domain}/api/telegram/webhook",
                    "secret_token": telegram.webhook_secret(),
                    "allowed_updates": ["message"],
                },
            )
            telegram.call("setMyCommands", {"commands": COMMANDS})
        except telegram.TelegramError as exc:
            raise CommandError(f"Telegram respondió: {exc}") from None
        self.stdout.write(self.style.SUCCESS(f"Listo: @{username} atiende en https://{domain}"))
