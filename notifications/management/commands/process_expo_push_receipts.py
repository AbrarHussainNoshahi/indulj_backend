import logging
from django.core.management.base import BaseCommand
from notifications.push_service import process_expo_push_receipts

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Processes pending Expo push receipts from https://exp.host/--/api/v2/push/getReceipts"

    def add_arguments(self, parser):
        parser.add_argument(
            '--batch-size',
            type=int,
            default=100,
            help="Maximum number of unprocessed tickets to check in this run (default: 100)",
        )

    def handle(self, *args, **options):
        batch_size = options.get('batch_size') or 100
        self.stdout.write(f"Checking up to {batch_size} pending Expo push receipt tickets...")

        summary = process_expo_push_receipts(batch_size=batch_size)

        self.stdout.write(
            self.style.SUCCESS(
                f"Receipt Processing Complete: "
                f"Processed: {summary['processed']} | "
                f"Delivered: {summary['delivered']} | "
                f"Errors: {summary['errors']} | "
                f"Tokens Deactivated: {summary['deactivated']}"
            )
        )

