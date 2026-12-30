"""HubSpot, con token de app privada.

Documentación consultada (diciembre de 2026, versión de API 2026-09):
- Búsqueda: https://developers.hubspot.com/docs/api-reference/latest/crm/search-the-crm
- Dueños: https://developers.hubspot.com/docs/api-reference/latest/crm/owners/get-owners
- Llamadas: https://developers.hubspot.com/docs/api-reference/latest/crm/activities/calls/guide
- Reuniones: https://developers.hubspot.com/docs/api-reference/latest/crm/activities/meetings/guide
- Límites y 429: https://developers.hubspot.com/docs/developer-tooling/platform/usage-guidelines

`hs_is_closed_won` y `amount_in_home_currency` son propiedades estándar de negocios que esas
páginas no describen: conviene confirmarlas contra un portal real.
"""

from datetime import UTC, datetime, timedelta

from integrations.crm.base import CrmClient, CrmEvent, Record, to_amount, to_datetime

API = "2026-09"
PAGE_SIZE = 200  # máximo de la búsqueda
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

# Una llamada registrada a mano no trae estado. Las que siguen en curso se modifican al terminar.
FINISHED_CALLS = {"", "COMPLETED", "BUSY", "NO_ANSWER"}

DEAL_PROPS = [
    "dealname",
    "amount",
    "amount_in_home_currency",
    "deal_currency_code",
    "closedate",
    "hs_is_closed_won",
    "hubspot_owner_id",
    "hs_lastmodifieddate",
]
CALL_PROPS = [
    "hs_call_title",
    "hs_call_status",
    "hs_timestamp",
    "hubspot_owner_id",
    "hs_lastmodifieddate",
]
MEETING_PROPS = [
    "hs_meeting_title",
    "hs_meeting_outcome",
    "hs_meeting_start_time",
    "hs_timestamp",
    "hs_createdate",
    "hubspot_owner_id",
    "hs_lastmodifieddate",
]


def millis(value: datetime) -> int:
    return (value - EPOCH) // timedelta(milliseconds=1)


class HubSpot(CrmClient):
    name = "HubSpot"
    base_url = "https://api.hubapi.com"
    min_interval = 0.21  # la búsqueda admite 5 peticiones por segundo y cuenta

    def auth_headers(self, token):
        return {"Authorization": f"Bearer {token}"}

    def quota_exhausted(self, response):
        try:
            return response.json().get("policyName") == "DAILY"
        except (ValueError, AttributeError):
            return False

    def check(self):
        self.request("GET", f"/crm/owners/{API}", params={"limit": 1})
        for kind in ("deals", "calls", "meetings"):
            self.request("POST", f"/crm/objects/{API}/{kind}/search", json={"limit": 1})

    def load_emails(self):
        emails, params = {}, {"limit": 100}
        while True:
            data = self.request("GET", f"/crm/owners/{API}", params=params)
            for owner in data.get("results") or []:
                emails[str(owner.get("id"))] = (owner.get("email") or "").strip().lower()
            after = next_after(data)
            if not after:
                return emails
            params["after"] = after

    def streams(self, since):
        won = {"propertyName": "hs_is_closed_won", "operator": "EQ", "value": "true"}
        return [
            self._pages("deals", DEAL_PROPS, since, self._deal, won),
            self._pages("calls", CALL_PROPS, since, self._call),
            self._pages("meetings", MEETING_PROPS, since, self._meeting),
        ]

    def _pages(self, kind, properties, since, normalize, *filters):
        """Avanza por fecha de modificación, no por `after`.

        `after` es una posición: si un registro ya leído cambia mientras paginamos, los demás se
        corren un puesto y uno se perdería. Además la búsqueda no pasa de 10.000 resultados.
        `after` sólo se usa cuando una página entera comparte la misma marca de tiempo.
        """
        floor, after = millis(since), None
        while True:
            body = {
                "filterGroups": [
                    {
                        "filters": [
                            {
                                "propertyName": "hs_lastmodifieddate",
                                "operator": "GTE",
                                "value": str(floor),
                            },
                            *filters,
                        ]
                    }
                ],
                "sorts": [{"propertyName": "hs_lastmodifieddate", "direction": "ASCENDING"}],
                "properties": properties,
                "limit": PAGE_SIZE,
            }
            if after:
                body["after"] = after
            data = self.request("POST", f"/crm/objects/{API}/{kind}/search", json=body)
            records = []
            for row in data.get("results") or []:
                props = row.get("properties") or {}
                modified = to_datetime(props.get("hs_lastmodifieddate") or row.get("updatedAt"))
                if modified is None:
                    continue
                record = Record(
                    modified=modified, owner_id=str(props.get("hubspot_owner_id") or "")
                )
                record.events = normalize(str(row["id"]), props, modified)
                records.append(record)
            yield records
            after = next_after(data)
            if not records or not after:
                return
            last = millis(records[-1].modified)
            if last > floor:
                floor, after = last, None

    def _deal(self, id_, props, modified):
        if str(props.get("hs_is_closed_won")).lower() != "true":
            return []
        currency = (props.get("deal_currency_code") or "").upper()
        # Los puntos por monto suponen la moneda de la organización.
        same = not currency or currency == self.currency
        amount = props.get("amount") if same else props.get("amount_in_home_currency")
        return [
            CrmEvent(
                external_id=f"deal:{id_}:won",
                type="deal.won",
                # La fecha de cierre se edita a mano y puede quedar en el futuro.
                occurred_at=min(to_datetime(props.get("closedate")) or modified, modified),
                title=props.get("dealname") or "",
                amount=to_amount(amount),
                payload={"deal_id": id_, "amount": props.get("amount"), "currency": currency},
            )
        ]

    def _call(self, id_, props, modified):
        if (props.get("hs_call_status") or "").upper() not in FINISHED_CALLS:
            return []
        return [
            CrmEvent(
                external_id=f"call:{id_}",
                type="call.logged",
                occurred_at=min(to_datetime(props.get("hs_timestamp")) or modified, modified),
                title=props.get("hs_call_title") or "",
                payload={"call_id": id_},
            )
        ]

    def _meeting(self, id_, props, modified):
        outcome = (props.get("hs_meeting_outcome") or "").upper().replace(" ", "_")
        start = to_datetime(props.get("hs_meeting_start_time") or props.get("hs_timestamp"))
        created = to_datetime(props.get("hs_createdate")) or modified
        title = props.get("hs_meeting_title") or ""
        payload = {"meeting_id": id_, "outcome": outcome}
        events = []
        # Una reunión anotada después de ocurrir no se "agendó": sólo cuenta como realizada.
        if outcome != "CANCELED" and (start is None or created <= start):
            events.append(
                CrmEvent(f"meeting:{id_}:booked", "meeting.booked", created, title, None, payload)
            )
        if outcome == "COMPLETED":
            held = min(start or modified, modified)
            events.append(
                CrmEvent(f"meeting:{id_}:held", "meeting.held", held, title, None, payload)
            )
        return events


def next_after(data: dict) -> str | None:
    return ((data.get("paging") or {}).get("next") or {}).get("after")
