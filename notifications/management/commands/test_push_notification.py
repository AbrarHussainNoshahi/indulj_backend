import json
from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth import get_user_model
from notifications.models import DeviceToken, Notification
from notifications.push_service import send_push_notification, is_expo_push_token

User = get_user_model()


class Command(BaseCommand):
    help = "Safely tests push notification dispatch for a single specified user (dry-run by default)"

    def add_arguments(self, parser):
        parser.add_argument(
            '--user-id',
            type=int,
            help="Target User ID to send test push notification to",
        )
        parser.add_argument(
            '--email',
            type=str,
            help="Target User Email to send test push notification to",
        )
        parser.add_argument(
            '--title',
            type=str,
            default="INDULJ Test Notification",
            help="Title of test notification",
        )
        parser.add_argument(
            '--body',
            type=str,
            default="This is a test notification from the INDULJ push service.",
            help="Body of test notification",
        )
        parser.add_argument(
            '--send',
            action='store_true',
            help="Execute actual push dispatch (without this flag, dry-run preview is shown)",
        )

    def handle(self, *args, **options):
        user_id = options.get('user_id')
        email = options.get('email')
        title = options.get('title')
        body = options.get('body')
        execute_send = options.get('send')

        if not user_id and not email:
            raise CommandError("Please specify either --user-id or --email for the target test user.")

        query = {}
        if user_id:
            query['id'] = user_id
        if email:
            query['email'] = email

        try:
            target_user = User.objects.get(**query)
        except User.DoesNotExist:
            raise CommandError(f"User matching {query} not found.")

        devices = list(DeviceToken.objects.filter(user=target_user, is_active=True))

        self.stdout.write(self.style.NOTICE("=== INDULJ PUSH NOTIFICATION TEST ==="))
        self.stdout.write(f"Recipient: {target_user.email} (ID: {target_user.id})")
        self.stdout.write(f"Active Registered Devices: {len(devices)}")

        if not devices:
            self.stdout.write(
                self.style.WARNING(
                    "No active registered devices found for this user. "
                    "Make sure the user has logged in and registered a push token in the mobile app."
                )
            )
            return

        for idx, dev in enumerate(devices, 1):
            masked_token = (
                f"{dev.registration_id[:16]}...{dev.registration_id[-6:]}"
                if len(dev.registration_id) > 22
                else dev.registration_id
            )
            is_expo = is_expo_push_token(dev.registration_id)
            self.stdout.write(
                f"  [{idx}] Platform: {dev.platform} | Provider: {dev.token_provider} | "
                f"Is Expo Token: {is_expo} | Token: {masked_token}"
            )

        self.stdout.write(f"\nPayload Preview:")
        self.stdout.write(f"  Title: {title}")
        self.stdout.write(f"  Body:  {body}")

        if not execute_send:
            self.stdout.write(
                self.style.SUCCESS(
                    "\n[DRY RUN ONLY] Pass the --send flag to dispatch the real notification to this user."
                )
            )
            return

        self.stdout.write(self.style.WARNING("\nExecuting push notification dispatch..."))

        # Create temporary in-app test notification
        test_notification = Notification.objects.create(
            user=target_user,
            type='system',
            title=title,
            message=body,
            metadata={'event_type': 'test_push', 'is_test': True},
        )

        results = send_push_notification(test_notification)

        self.stdout.write(
            self.style.SUCCESS(
                f"\nDispatch Results:\n"
                f"  Sent Count:         {results['sent_count']}\n"
                f"  Failed Count:       {results['failed_count']}\n"
                f"  Tickets Created:    {results['tickets_created']}\n"
                f"  Tokens Deactivated: {results['deactivated_tokens']}"
            )
        )

