"""Pipedrive, con token de API personal.

Documentación consultada (diciembre de 2026):
- Especificación v2 (deals, activities): https://developers.pipedrive.com/docs/api/v1/openapi-v2.yaml
- Especificación v1 (users): https://developers.pipedrive.com/docs/api/v1/openapi.yaml
- Autenticación: https://pipedrive.readme.io/docs/core-api-concepts-authentication
- Límites y 429: https://pipedrive.readme.io/docs/core-api-concepts-rate-limiting
"""

from datetime import UTC

from integrations.crm.base import CrmClient, CrmEvent, Record, to_amount, to_datetime, to_float

PAGE_SIZE = 500  # máximo de la v2

# Tipos de actividad de fábrica. Los personalizados y las tareas no dan puntos.
ACTIVITY_EVENTS = {"call": "call.logged", "meeting": "meeting.held", "email": "email.sent"}


class Pipedrive(CrmClient):
    name = "Pipedrive"
    base_url = "https://api.pipedrive.com"

    def auth_headers(self, token):
        return {"x-api-token": token}

    def retry_after(self, response):
        # La ventana es de 2 s; la documentación no fija la unidad de la cabecera, leemos segundos.
        return to_float(
            response.headers.get("retry-after") or response.headers.get("x-ratelimit-reset")
        )

    def check(self):
        self.request("GET", "/v1/users/me")
        self.request("GET", "/api/v2/deals", params={"limit": 1})
        self.request("GET", "/api/v2/activities", params={"limit": 1})

    def load_emails(self):
        data = self.request("GET", "/v1/users")
        return {
            str(user.get("id")): (user.get("email") or "").strip().lower()
            for user in data.get("data") or []
        }

    def streams(self, since):
        return [
            self._pages("deals", {"status": "won"}, since, self._deal),
            self._pages("activities", {"done": "true"}, since, self._activity),
        ]

    def _pages(self, kind, filters, since, normalize):
        params = {
            **filters,
            # Sin fracciones de segundo. Truncar relee algo, nunca salta.
            "updated_since": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sort_by": "update_time",
            "sort_direction": "asc",
            "limit": PAGE_SIZE,
        }
        while True:
            data = self.request("GET", f"/api/v2/{kind}", params=params)
            records = []
            for row in data.get("data") or []:
                modified = to_datetime(row.get("update_time"))
                if modified is None:
                    continue
                record = Record(modified=modified, owner_id=str(row.get("owner_id") or ""))
                if not row.get("is_deleted"):
                    record.events = normalize(row, modified)
                records.append(record)
            yield records
            cursor = (data.get("additional_data") or {}).get("next_cursor")
            if not cursor:
                return
            params["cursor"] = cursor

    def _deal(self, row, modified):
        if row.get("status") != "won":
            return []
        currency = (row.get("currency") or "").upper()
        # Pipedrive no da el valor convertido. En otra moneda el negocio cuenta, pero sin monto:
        # tomar 1.000 USD por 1.000 COP (o al revés) desordenaría los puntos.
        same = not currency or currency == self.currency
        return [
            CrmEvent(
                external_id=f"deal:{row['id']}:won",
                type="deal.won",
                occurred_at=min(to_datetime(row.get("won_time")) or modified, modified),
                title=row.get("title") or "",
                amount=to_amount(row.get("value")) if same else None,
                payload={"deal_id": row["id"], "value": row.get("value"), "currency": currency},
            )
        ]

    def _activity(self, row, modified):
        type_ = ACTIVITY_EVENTS.get(row.get("type"))
        if not type_ or not row.get("done"):
            return []
        done = to_datetime(row.get("marked_as_done_time")) or modified
        return [
            CrmEvent(
                external_id=f"activity:{row['id']}",
                type=type_,
                occurred_at=min(done, modified),
                title=row.get("subject") or "",
                payload={"activity_id": row["id"], "activity_type": row.get("type")},
            )
        ]
