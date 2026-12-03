"""The daily maintenance pass. Wire this to a scheduler in deployment."""

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Daily housekeeping: delete expired exception crops."

    def handle(self, *args, **options):
        call_command("prune_crops")
