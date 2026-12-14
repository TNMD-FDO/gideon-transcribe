"""Read one admin setting from the server's command line.

    docker compose exec -T app python manage.py show_setting engine_address

Prints one line, `value=` and the setting as the panel holds it, and changes
nothing: no row is written to the audit log, because nothing moved.
`./transcribe engine local off` uses it to see whether the AI assistant
already points at another engine before it decides what to leave alone
(v1.268.6, ADR 0031).
"""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from core import settings_store


class Command(BaseCommand):
    help = "Print one admin setting's value. Reads only; writes no audit row."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "key", help="the setting's key, as core/settings_store.py names it"
        )

    def handle(self, *args, **options) -> None:
        key = options["key"]
        try:
            settings_store.definition(key)
        except KeyError:
            raise CommandError(f"there is no setting called {key!r}") from None
        value = settings_store.get(key)
        # One line whatever the value holds, so the script reads it whole.
        self.stdout.write("value=" + " ".join(str(value).split()))
