from django.apps import AppConfig
from django.db import connections
from django.db.models.signals import post_migrate

# Supabase publica el esquema `public` por PostgREST. Con RLS activo y sin políticas, sólo entra
# el dueño de las tablas, que es el rol con el que se conecta Django.
ENABLE_RLS = """
DO $$
DECLARE t record;
BEGIN
    FOR t IN
        SELECT schemaname, tablename FROM pg_tables
        WHERE schemaname = current_schema() AND tableowner = current_user AND NOT rowsecurity
    LOOP
        EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', t.schemaname, t.tablename);
    END LOOP;
END $$
"""


def enable_row_level_security(using, **_):
    connection = connections[using]
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(ENABLE_RLS)


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        # `sender=self`: la señal llega una vez por app; basta con una pasada por `migrate`.
        post_migrate.connect(enable_row_level_security, sender=self, dispatch_uid="core.rls")
