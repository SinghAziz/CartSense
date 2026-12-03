"""Delete exception crops 24 hours after their question was answered."""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from carts.crops import delete_crop, crop_file
from carts.models import Exception as ReviewException

DEFAULT_HOURS = 24


class Command(BaseCommand):
    help = "Delete crops of resolved exceptions older than 24 hours."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=DEFAULT_HOURS)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(hours=options["hours"])
        reviews = ReviewException.objects.filter(
            crop_deleted_at__isnull=True,
            resolved_at__lt=cutoff,
        ).exclude(status=ReviewException.Status.OPEN)
        deleted = 0
        for review in reviews:
            if not review.crop:
                review.crop_deleted_at = timezone.now()
                review.save(update_fields=["crop_deleted_at"])
                continue
            exists = crop_file(review).is_file()
            if not options["dry_run"]:
                delete_crop(review)
                review.crop_deleted_at = timezone.now()
                review.save(update_fields=["crop_deleted_at"])
            if exists:
                deleted += 1
        verb = "would delete" if options["dry_run"] else "deleted"
        self.stdout.write(f"{verb} {deleted} crop(s) older than {options['hours']}h")
