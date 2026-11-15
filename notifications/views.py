import logging
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from .models import Notification, DeviceToken
from .serializers import NotificationSerializer, DeviceTokenSerializer
from .utils import check_and_expire_happy_hours

logger = logging.getLogger(__name__)

class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        check_and_expire_happy_hours()
        user = request.user
        qs = Notification.objects.select_related(
            'related_order',
            'related_deal',
            'related_happy_hour',
            'related_restaurant'
        ).filter(user=user)

        # Filters
        notification_type = request.query_params.get('type')
        if notification_type and notification_type != 'all':
            qs = qs.filter(type=notification_type)

        is_read_param = request.query_params.get('is_read')
        if is_read_param:
            if is_read_param.lower() == 'true':
                qs = qs.filter(is_read=True)
            elif is_read_param.lower() == 'false':
                qs = qs.filter(is_read=False)

        unread_param = request.query_params.get('unread')
        if unread_param and unread_param.lower() == 'true':
            qs = qs.filter(is_read=False)

        unread_count = Notification.objects.filter(user=user, is_read=False).count()
        count = qs.count()

        limit = request.query_params.get('limit')
        if limit:
            try:
                limit = int(limit)
                qs = qs[:limit]
            except ValueError:
                pass

        serializer = NotificationSerializer(qs, many=True, context={'request': request})
        return Response({
            "success": True,
            "count": count,
            "unread_count": unread_count,
            "data": serializer.data
        })


class NotificationUnreadCountView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        check_and_expire_happy_hours()
        unread_count = Notification.objects.filter(user=request.user, is_read=False).count()
        return Response({
            "success": True,
            "count": unread_count,
            "unread_count": unread_count
        })


class MarkAllReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        Notification.objects.filter(user=request.user, is_read=False).update(
            is_read=True,
            read_at=timezone.now()
        )
        return Response({
            "success": True,
            "message": "All notifications marked as read."
        })


class ClearAllView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        qs = Notification.objects.filter(user=request.user)
        only_read = request.query_params.get('only_read')
        if only_read and only_read.lower() == 'true':
            qs = qs.filter(is_read=True)
        
        count, _ = qs.delete()
        return Response({
            "success": True,
            "message": f"Successfully cleared {count} notifications."
        })


class MarkReadView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, user=request.user)
        except Notification.DoesNotExist:
            return Response({
                "success": False,
                "message": "Notification not found."
            }, status=status.HTTP_404_NOT_FOUND)

        notification.mark_read()
        serializer = NotificationSerializer(notification, context={'request': request})
        return Response({
            "success": True,
            "data": serializer.data
        })


class DeleteNotificationView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, user=request.user)
        except Notification.DoesNotExist:
            return Response({
                "success": False,
                "message": "Notification not found."
            }, status=status.HTTP_404_NOT_FOUND)

        notification.delete()
        return Response({
            "success": True,
            "message": "Notification deleted."
        })


class RegisterDeviceView(APIView):
    """
    POST /api/notifications/devices/register/
    Payload: {
        "registration_id": "<ExpoPushToken[...] | FCM/APNs token>",
        "platform": "android" | "ios" | "web",
        "token_provider": "expo" | "fcm" | "apns" (optional, auto-detected if omitted),
        "device_name": "<optional string>",
        "app_version": "<optional string>"
    }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        registration_id = request.data.get('registration_id', '').strip()
        platform = request.data.get('platform', 'android').strip().lower()
        token_provider = request.data.get('token_provider', '').strip().lower()
        device_name = request.data.get('device_name', '').strip()[:150]
        app_version = request.data.get('app_version', '').strip()[:50]

        if not registration_id:
            return Response({
                "success": False,
                "message": "registration_id is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        if platform not in ['android', 'ios', 'web']:
            platform = 'android'

        # Auto-detect token provider if not explicitly provided
        if not token_provider or token_provider not in ['expo', 'fcm', 'apns']:
            if registration_id.startswith('ExponentPushToken[') or registration_id.startswith('ExpoPushToken['):
                token_provider = 'expo'
            else:
                token_provider = 'expo'

        # Update or create device token for current user, re-assigning if previous user was on this physical device
        device, created = DeviceToken.objects.update_or_create(
            registration_id=registration_id,
            defaults={
                'user': request.user,
                'platform': platform,
                'token_provider': token_provider,
                'device_name': device_name,
                'app_version': app_version,
                'is_active': True,
            }
        )

        logger.info(
            f"[PushDeviceRegister] User {request.user.email} (ID: {request.user.id}) "
            f"registered device {device.id}: platform={platform}, provider={token_provider}, "
            f"token={registration_id[:16]}..., created={created}"
        )

        serializer = DeviceTokenSerializer(device)
        return Response({
            "success": True,
            "message": "Device registered successfully.",
            "data": serializer.data,
            "user_id": request.user.id,
            "user_email": request.user.email,
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class UnregisterDeviceView(APIView):
    """
    POST /api/notifications/devices/unregister/
    Payload: { "registration_id": "<ExpoPushToken[...] | FCM/APNs token>" }
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        registration_id = request.data.get('registration_id', '').strip()
        if not registration_id:
            return Response({
                "success": False,
                "message": "registration_id is required."
            }, status=status.HTTP_400_BAD_REQUEST)

        updated_count = DeviceToken.objects.filter(
            user=request.user,
            registration_id=registration_id
        ).update(is_active=False)

        logger.info(
            f"[PushDeviceUnregister] User {request.user.email} (ID: {request.user.id}) "
            f"unregistered device (updated_count={updated_count})"
        )

        return Response({
            "success": True,
            "message": f"Device {'unregistered' if updated_count else 'not found'}."
        })
