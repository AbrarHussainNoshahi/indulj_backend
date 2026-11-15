import json
import logging
import os
import requests
from django.conf import settings

logger = logging.getLogger(__name__)

EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"
EXPO_RECEIPTS_URL = "https://exp.host/--/api/v2/push/getReceipts"

_cached_credentials = None
_cached_project_id = None


def is_expo_push_token(token: str) -> bool:
    """
    Verifies if a token follows the ExpoPushToken format.
    Accepts ExponentPushToken[...] or ExpoPushToken[...].
    """
    if not isinstance(token, str):
        return False
    t = token.strip()
    return (t.startswith("ExponentPushToken[") or t.startswith("ExpoPushToken[")) and t.endswith("]")


def get_expo_headers() -> dict:
    """
    Constructs the HTTP headers for Expo Push Service requests.
    Includes optional EXPO_ACCESS_TOKEN if configured.
    """
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip, deflate",
        "Content-Type": "application/json",
    }
    expo_access_token = getattr(settings, 'EXPO_ACCESS_TOKEN', None) or os.environ.get('EXPO_ACCESS_TOKEN')
    if expo_access_token:
        headers["Authorization"] = f"Bearer {expo_access_token.strip()}"
    return headers


def should_send_push_for_user(user, notification_type: str) -> bool:
    """
    Checks user notification preferences before sending push.
    Respects deals and happy hour preference flags while defaulting system/points/rewards to enabled.
    """
    try:
        prefs = getattr(user, 'notification_prefs', None)
        if not prefs:
            return True

        notif_type = (notification_type or '').lower()
        if notif_type == 'deal':
            return getattr(prefs, 'push_deals', getattr(prefs, 'email_deals', True))
        elif notif_type == 'happy_hour':
            return getattr(prefs, 'push_happy_hours', getattr(prefs, 'email_happy_hours', True))

        return True
    except Exception as e:
        logger.debug(f"Error checking notification preferences: {e}")
        return True


def send_push_notification(notification) -> dict:
    """
    Primary push notification dispatcher using the Expo Push Service.
    Sends push notification to all active devices of the notification recipient.
    Preserves FCM fallback if a raw FCM token is encountered.
    """
    results = {
        "sent_count": 0,
        "failed_count": 0,
        "tickets_created": 0,
        "deactivated_tokens": 0,
    }

    try:
        from .models import DeviceToken, ExpoPushTicket

        if not notification or not notification.user:
            return results

        user = notification.user

        # Check user notification preferences
        if not should_send_push_for_user(user, notification.type):
            logger.info(
                f"[PushNotification] User {user.id} has disabled notifications for type '{notification.type}'."
            )
            return results

        active_devices = list(DeviceToken.objects.filter(
            user=user,
            is_active=True
        ))

        if not active_devices:
            logger.debug(f"[PushNotification] No active devices found for user {user.id}.")
            return results

        # Determine badge count
        try:
            unread_count = user.notifications.filter(is_read=False).count()
        except Exception:
            unread_count = 1

        # Extract event identifier from metadata or fallback to type
        metadata = notification.metadata if isinstance(notification.metadata, dict) else {}
        event_type = metadata.get('event_type') or metadata.get('action') or notification.type or ''

        # Build cross-platform payload (strings for reliable native handling)
        data_payload = {
            'notification_id': str(notification.id),
            'type': str(notification.type or ''),
            'event_type': str(event_type),
            'title': str(notification.title or ''),
            'message': str(notification.message or ''),
            'action_url': str(getattr(notification, 'action_url', '') or metadata.get('action_url') or ''),
            'restaurant_id': str(notification.related_restaurant_id or ''),
            'deal_id': str(notification.related_deal_id or ''),
            'happy_hour_id': str(notification.related_happy_hour_id or ''),
            'order_id': str(notification.related_order_id or ''),
        }

        for k, v in metadata.items():
            if v is not None and k not in data_payload:
                data_payload[str(k)] = str(v)

        # Separate Expo push tokens from any legacy raw tokens
        expo_devices = []
        raw_devices = []

        for device in active_devices:
            reg_id = device.registration_id.strip()
            if is_expo_push_token(reg_id) or device.token_provider == 'expo':
                expo_devices.append(device)
            else:
                raw_devices.append(device)

        # Dispatch Expo push notifications
        if expo_devices:
            messages = []
            device_lookup = {}

            for device in expo_devices:
                messages.append({
                    "to": device.registration_id,
                    "title": notification.title,
                    "body": notification.message,
                    "data": data_payload,
                    "sound": "default",
                    "badge": unread_count,
                    "channelId": "default",
                    "priority": "high",
                })
                device_lookup[device.registration_id] = device

            # Batch send to Expo in chunks of 100
            chunk_size = 100
            for i in range(0, len(messages), chunk_size):
                chunk = messages[i:i + chunk_size]
                try:
                    resp = requests.post(
                        EXPO_PUSH_URL,
                        headers=get_expo_headers(),
                        json=chunk,
                        timeout=10,
                    )
                    if resp.status_code == 200:
                        res_json = resp.json()
                        tickets_data = res_json.get('data', [])

                        for idx, ticket in enumerate(tickets_data):
                            dev = device_lookup.get(chunk[idx]['to'])
                            ticket_status = ticket.get('status')

                            if ticket_status == 'ok':
                                ticket_id = ticket.get('id')
                                if ticket_id and dev:
                                    ExpoPushTicket.objects.create(
                                        ticket_id=ticket_id,
                                        device_token=dev,
                                        notification=notification,
                                        status='ok',
                                    )
                                    results["tickets_created"] += 1
                                results["sent_count"] += 1

                            elif ticket_status == 'error':
                                results["failed_count"] += 1
                                error_code = ticket.get('details', {}).get('error', '')
                                err_msg = ticket.get('message', '')
                                logger.warning(
                                    f"[PushNotification] Expo ticket error for device {dev.id if dev else 'unknown'}: "
                                    f"{error_code} - {err_msg}"
                                )
                                if error_code in ['DeviceNotRegistered', 'MismatchSenderId'] and dev:
                                    dev.is_active = False
                                    dev.save(update_fields=['is_active'])
                                    results["deactivated_tokens"] += 1

                    else:
                        results["failed_count"] += len(chunk)
                        logger.warning(
                            f"[PushNotification] Expo service error [{resp.status_code}]: {resp.text}"
                        )
                except Exception as chunk_err:
                    results["failed_count"] += len(chunk)
                    logger.warning(f"[PushNotification] Error sending Expo chunk: {chunk_err}")

        # If raw devices exist, execute direct FCM fallback
        if raw_devices:
            _send_legacy_raw_push(raw_devices, notification, data_payload, unread_count)

    except Exception as e:
        logger.warning(f"[PushNotification] send_push_notification error: {e}")

    return results


def process_expo_push_receipts(batch_size: int = 100) -> dict:
    """
    Retrieves and processes Expo push receipts for tickets pending verification.
    Deactivates tokens with 'DeviceNotRegistered'.
    """
    summary = {
        "processed": 0,
        "delivered": 0,
        "errors": 0,
        "deactivated": 0,
    }

    try:
        from .models import ExpoPushTicket

        unprocessed = list(
            ExpoPushTicket.objects.filter(is_processed=False).select_related('device_token')[:batch_size]
        )
        if not unprocessed:
            return summary

        ticket_map = {t.ticket_id: t for t in unprocessed}
        ticket_ids = list(ticket_map.keys())

        resp = requests.post(
            EXPO_RECEIPTS_URL,
            headers=get_expo_headers(),
            json={"ids": ticket_ids},
            timeout=10,
        )

        if resp.status_code == 200:
            receipts = resp.json().get('data', {})

            for ticket_id, receipt in receipts.items():
                ticket = ticket_map.get(ticket_id)
                if not ticket:
                    continue

                receipt_status = receipt.get('status')
                ticket.is_processed = True
                ticket.details = receipt

                if receipt_status == 'ok':
                    ticket.status = 'delivered'
                    ticket.save(update_fields=['is_processed', 'status', 'details', 'updated_at'])
                    summary["delivered"] += 1
                else:
                    ticket.status = 'error'
                    ticket.error_message = receipt.get('message', '')
                    ticket.save(update_fields=['is_processed', 'status', 'error_message', 'details', 'updated_at'])
                    summary["errors"] += 1

                    err_code = receipt.get('details', {}).get('error', '')
                    if err_code in ['DeviceNotRegistered', 'MismatchSenderId'] and ticket.device_token:
                        ticket.device_token.is_active = False
                        ticket.device_token.save(update_fields=['is_active'])
                        summary["deactivated"] += 1
                        logger.info(
                            f"[PushNotification] Deactivated dead token for device {ticket.device_token.id} ({err_code})"
                        )

                summary["processed"] += 1
        else:
            logger.warning(
                f"[PushNotification] Receipt check failed [{resp.status_code}]: {resp.text}"
            )

    except Exception as e:
        logger.warning(f"[PushNotification] process_expo_push_receipts error: {e}")

    return summary


def _send_legacy_raw_push(raw_devices, notification, data_payload, unread_count):
    """
    Optional direct FCM fallback for any legacy raw device tokens.
    """
    try:
        creds, project_id = get_firebase_credentials()
        if not creds or not project_id:
            return

        url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
        headers = {
            'Authorization': f'Bearer {creds.token}',
            'Content-Type': 'application/json; UTF-8',
        }

        for device in raw_devices:
            message_body = {
                "message": {
                    "token": device.registration_id,
                    "notification": {
                        "title": notification.title,
                        "body": notification.message,
                    },
                    "data": data_payload,
                    "android": {
                        "priority": "HIGH",
                        "notification": {
                            "sound": "default",
                            "channel_id": "default",
                        }
                    },
                    "apns": {
                        "payload": {
                            "aps": {
                                "sound": "default",
                                "badge": unread_count,
                                "content-available": 1,
                            }
                        }
                    }
                }
            }
            try:
                r = requests.post(url, headers=headers, json=message_body, timeout=10)
                if r.status_code != 200 and ("UNREGISTERED" in r.text or "NOT_FOUND" in r.text):
                    device.is_active = False
                    device.save(update_fields=['is_active'])
            except Exception:
                pass
    except Exception:
        pass


def get_firebase_credentials():
    """
    Legacy helper preserved for backward compatibility.
    """
    global _cached_credentials, _cached_project_id
    if _cached_credentials and _cached_credentials.valid:
        return _cached_credentials, _cached_project_id

    try:
        from google.oauth2 import service_account
        import google.auth.transport.requests

        scopes = ['https://www.googleapis.com/auth/firebase.messaging']
        path = getattr(settings, 'FIREBASE_SERVICE_ACCOUNT_PATH', None) or os.environ.get('FIREBASE_SERVICE_ACCOUNT_PATH')
        raw_json = getattr(settings, 'FIREBASE_SERVICE_ACCOUNT_JSON', None) or os.environ.get('FIREBASE_SERVICE_ACCOUNT_JSON')

        creds = None
        project_id = None

        if path and os.path.exists(path):
            creds = service_account.Credentials.from_service_account_file(path, scopes=scopes)
            project_id = creds.project_id
        elif raw_json:
            info = json.loads(raw_json)
            creds = service_account.Credentials.from_service_account_info(info, scopes=scopes)
            project_id = creds.project_id
        else:
            default_path = os.path.join(settings.BASE_DIR, 'firebase-service-account.json')
            if os.path.exists(default_path):
                creds = service_account.Credentials.from_service_account_file(default_path, scopes=scopes)
                project_id = creds.project_id

        if creds:
            request = google.auth.transport.requests.Request()
            creds.refresh(request)
            _cached_credentials = creds
            _cached_project_id = project_id or getattr(settings, 'FIREBASE_PROJECT_ID', None) or os.environ.get('FIREBASE_PROJECT_ID')
            return _cached_credentials, _cached_project_id
    except Exception as e:
        logger.warning(f"Error initializing Firebase credentials: {e}")

    return None, getattr(settings, 'FIREBASE_PROJECT_ID', None) or os.environ.get('FIREBASE_PROJECT_ID')
