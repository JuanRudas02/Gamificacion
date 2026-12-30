from django.core.management.base import BaseCommand, CommandError

from core.models import Organization, User
from core.services import check_password_strength
from game.demo import create_demo_org, delete_orgs


class Command(BaseCommand):
    help = "Crea una organización de demostración permanente, con dueña demo@racha.app."

    def add_arguments(self, parser):
        parser.add_argument("password", help="Contraseña de la dueña")
        parser.add_argument("--email", default="demo@racha.app")
        parser.add_argument(
            "--reset", action="store_true", help="Borra antes la organización de esa cuenta"
        )

    def handle(self, *, password, email, reset, **_):
        email = email.strip().lower()
        try:
            check_password_strength(password, email=email)
        except Exception as error:
            raise CommandError(str(error)) from None
        if User.objects.filter(email=email).exists():
            if not reset:
                raise CommandError(f"{email} ya existe. Usa --reset para borrarla y crearla.")
            delete_orgs(Organization.objects.filter(members__user__email=email).distinct())
            User.objects.filter(email=email).delete()
        owner = create_demo_org(email=email, password=password, expires=False)
        self.stdout.write(self.style.SUCCESS(f"Lista «{owner.org.name}». Entra con {email}."))
