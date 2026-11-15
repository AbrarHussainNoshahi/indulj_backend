from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from django.contrib.auth import get_user_model
from django.utils import timezone
from notifications.models import Notification
from notifications.utils import create_notification, notify_admins

User = get_user_model()

class NotificationAPITests(APITestCase):
    def setUp(self):
        # Create test users
        self.user = User.objects.create_user(
            email="user@example.com",
            password="password123",
            full_name="Regular User",
            role="user"
        )
        self.admin = User.objects.create_user(
            email="admin@example.com",
            password="password123",
            full_name="Admin User",
            role="admin"
        )
        
        # Create some notifications
        self.notif1 = create_notification(
            user=self.user,
            type="system",
            title="System Alert",
            message="Welcome to the platform!"
        )
        self.notif2 = create_notification(
            user=self.user,
            type="deal",
            title="New Deal",
            message="Check out this new deal!"
        )
        
    def test_notification_model_properties(self):
        self.assertEqual(self.notif1.status, "unread")
        self.notif1.mark_read()
        self.assertEqual(self.notif1.status, "read")
        self.assertTrue(self.notif1.is_read)
        self.assertIsNotNone(self.notif1.read_at)

    def test_get_notifications_unauthenticated(self):
        url = reverse('notification-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_notifications_list(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['count'], 2)
        self.assertEqual(response.data['unread_count'], 2)
        
    def test_get_notifications_list_filtering(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-list')
        
        # Filter by type
        response = self.client.get(url, {'type': 'system'})
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['data'][0]['type'], 'system')
        
        # Filter by unread
        response = self.client.get(url, {'unread': 'true'})
        self.assertEqual(response.data['count'], 2)
        
        # Mark one read
        self.notif1.mark_read()
        response = self.client.get(url, {'unread': 'true'})
        self.assertEqual(response.data['count'], 1)

    def test_get_unread_count(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-unread-count')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['unread_count'], 2)

    def test_mark_read(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-read', kwargs={'pk': self.notif1.id})
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['data']['is_read'], True)
        
        # Verify db updated
        self.notif1.refresh_from_db()
        self.assertTrue(self.notif1.is_read)

    def test_mark_all_read(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-mark-all-read')
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.notif1.refresh_from_db()
        self.notif2.refresh_from_db()
        self.assertTrue(self.notif1.is_read)
        self.assertTrue(self.notif2.is_read)

    def test_delete_notification(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-delete', kwargs={'pk': self.notif1.id})
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(Notification.objects.filter(id=self.notif1.id).exists())

    def test_clear_all(self):
        self.client.force_authenticate(user=self.user)
        url = reverse('notification-clear-all')
        
        # Test clear only read (currently 0 read)
        response = self.client.delete(f"{url}?only_read=true")
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 2)
        
        # Mark one read, try again
        self.notif1.mark_read()
        response = self.client.delete(f"{url}?only_read=true")
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 1)
        self.assertFalse(Notification.objects.filter(id=self.notif1.id).exists())
        
        # Clear all remaining
        response = self.client.delete(url)
        self.assertEqual(Notification.objects.filter(user=self.user).count(), 0)

    def test_notify_admins(self):
        notify_admins(
            type="system",
            title="System Maintenance",
            message="Maintenance tonight."
        )
        # Regular user should not get it, only admins
        self.assertEqual(Notification.objects.filter(user=self.user, title="System Maintenance").count(), 0)
        self.assertEqual(Notification.objects.filter(user=self.admin, title="System Maintenance").count(), 1)

    def test_device_registration_and_unregistration(self):
        from notifications.models import DeviceToken
        self.client.force_authenticate(user=self.user)

        # Register Expo device token
        expo_token = "ExponentPushToken[xxxxxxxxxxxxxxxxxxxxxx]"
        response = self.client.post(
            reverse('device-register'),
            {
                "registration_id": expo_token,
                "platform": "android",
                "device_name": "Pixel 7 Pro",
                "app_version": "1.0.0",
            },
            format='json'
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['data']['platform'], 'android')
        self.assertEqual(response.data['data']['token_provider'], 'expo')

        # Verify database record
        device = DeviceToken.objects.get(registration_id=expo_token)
        self.assertEqual(device.user, self.user)
        self.assertTrue(device.is_active)
        self.assertEqual(device.device_name, "Pixel 7 Pro")

        # Unregister device
        unreg_res = self.client.post(
            reverse('device-unregister'),
            {"registration_id": expo_token},
            format='json'
        )
        self.assertEqual(unreg_res.status_code, status.HTTP_200_OK)
        device.refresh_from_db()
        self.assertFalse(device.is_active)

    def test_device_reassignment_on_user_switch(self):
        from notifications.models import DeviceToken
        expo_token = "ExponentPushToken[device-switch-token-12345]"

        # User 1 registers device
        self.client.force_authenticate(user=self.user)
        self.client.post(
            reverse('device-register'),
            {"registration_id": expo_token, "platform": "android"},
            format='json'
        )
        device = DeviceToken.objects.get(registration_id=expo_token)
        self.assertEqual(device.user, self.user)

        # User 2 logs in on the same phone and registers the same token
        self.client.force_authenticate(user=self.admin)
        res2 = self.client.post(
            reverse('device-register'),
            {"registration_id": expo_token, "platform": "android"},
            format='json'
        )
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        device.refresh_from_db()
        # Should now be assigned to admin, active, and only 1 record exists
        self.assertEqual(device.user, self.admin)
        self.assertTrue(device.is_active)
        self.assertEqual(DeviceToken.objects.filter(registration_id=expo_token).count(), 1)

    def test_expo_push_send_and_receipt_processing(self):
        from unittest.mock import patch
        from notifications.models import DeviceToken, ExpoPushTicket
        from notifications.push_service import send_push_notification, process_expo_push_receipts

        token_str = "ExponentPushToken[mock-ticket-test-token]"
        dev = DeviceToken.objects.create(
            user=self.user,
            registration_id=token_str,
            platform="android",
            token_provider="expo",
            is_active=True,
        )

        # Mock Expo Push API response
        mock_send_response = {
            "data": [
                {"status": "ok", "id": "11111111-2222-3333-4444-555555555555"}
            ]
        }
        with patch('requests.post') as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.json.return_value = mock_send_response

            res = send_push_notification(self.notif1)
            self.assertEqual(res['sent_count'], 1)
            self.assertEqual(res['tickets_created'], 1)

            # Verify ticket created
            ticket = ExpoPushTicket.objects.get(ticket_id="11111111-2222-3333-4444-555555555555")
            self.assertEqual(ticket.device_token, dev)
            self.assertFalse(ticket.is_processed)

        # Mock Expo Receipt API response
        mock_receipt_response = {
            "data": {
                "11111111-2222-3333-4444-555555555555": {
                    "status": "ok"
                }
            }
        }
        with patch('requests.post') as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.json.return_value = mock_receipt_response

            summary = process_expo_push_receipts(batch_size=10)
            self.assertEqual(summary['processed'], 1)
            self.assertEqual(summary['delivered'], 1)
            ticket.refresh_from_db()
            self.assertTrue(ticket.is_processed)
            self.assertEqual(ticket.status, 'delivered')

    def test_device_not_registered_deactivates_token(self):
        from unittest.mock import patch
        from notifications.models import DeviceToken, ExpoPushTicket
        from notifications.push_service import send_push_notification, process_expo_push_receipts

        token_str = "ExponentPushToken[unregistered-device-token]"
        dev = DeviceToken.objects.create(
            user=self.user,
            registration_id=token_str,
            platform="android",
            token_provider="expo",
            is_active=True,
        )

        # Mock Expo error in send
        mock_send_err = {
            "data": [
                {
                    "status": "error",
                    "message": '"ExponentPushToken[...]" is not registered',
                    "details": {"error": "DeviceNotRegistered"}
                }
            ]
        }
        with patch('requests.post') as mock_post:
            mock_post.return_value.status_code = 200
            mock_post.return_value.json.return_value = mock_send_err

            res = send_push_notification(self.notif2)
            self.assertEqual(res['deactivated_tokens'], 1)
            dev.refresh_from_db()
            self.assertFalse(dev.is_active)

