from rest_framework import serializers
from .models import Notification, DeviceToken

class DeviceTokenSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeviceToken
        fields = [
            'id',
            'registration_id',
            'platform',
            'token_provider',
            'device_name',
            'app_version',
            'is_active',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'is_active', 'created_at', 'updated_at']

class NotificationSerializer(serializers.ModelSerializer):
    status = serializers.ReadOnlyField()
    related_order_number = serializers.SerializerMethodField()
    related_deal_title = serializers.SerializerMethodField()
    related_happy_hour_title = serializers.SerializerMethodField()
    related_restaurant_name = serializers.SerializerMethodField()
    related_title = serializers.SerializerMethodField()
    action_url = serializers.SerializerMethodField()

    class Meta:
        model = Notification
        fields = [
            'id',
            'type',
            'title',
            'message',
            'status',
            'is_read',
            'read_at',
            'related_order',
            'related_order_number',
            'related_deal',
            'related_deal_title',
            'related_happy_hour',
            'related_happy_hour_title',
            'related_restaurant',
            'related_restaurant_name',
            'related_title',
            'action_url',
            'metadata',
            'created_at',
        ]

    def get_related_order_number(self, obj):
        return obj.related_order.order_number if obj.related_order else None

    def get_related_deal_title(self, obj):
        return obj.related_deal.title if obj.related_deal else None

    def get_related_happy_hour_title(self, obj):
        return obj.related_happy_hour.title if obj.related_happy_hour else None

    def get_related_restaurant_name(self, obj):
        return obj.related_restaurant.name if obj.related_restaurant else None

    def get_related_title(self, obj):
        if obj.related_order:
            return obj.related_order.order_number
        if obj.related_deal:
            return obj.related_deal.title
        if obj.related_happy_hour:
            return obj.related_happy_hour.title
        if obj.related_restaurant:
            return obj.related_restaurant.name
        return None

    def get_action_url(self, obj):
        if obj.metadata and isinstance(obj.metadata, dict) and obj.metadata.get('action_url'):
            return obj.metadata.get('action_url')

        request = self.context.get('request')
        user = request.user if request else None
        role = getattr(user, 'role', 'user') if user else 'user'

        if obj.type == 'feedback':
            if role == 'admin':
                feedback_id = obj.metadata.get('feedback_id') if isinstance(obj.metadata, dict) else None
                return f'/admin/dashboard/feedback?id={feedback_id}' if feedback_id else '/admin/dashboard/feedback'
            return '/dashboard'

        elif obj.type == 'order':
            if role == 'restaurant':
                return '/restaurant/dashboard/res_orders'
            elif role == 'admin':
                return '/admin/dashboard/orders'
            else:
                return '/dashboard/orders'

        elif obj.type == 'happy_hour':
            is_hh_deal = False
            if obj.metadata and isinstance(obj.metadata, dict) and (obj.metadata.get('is_deal') or obj.metadata.get('is_happy_hour_deal')):
                is_hh_deal = True
            elif obj.related_happy_hour and getattr(obj.related_happy_hour, 'is_deal', False):
                is_hh_deal = True
            elif 'deal' in (obj.title or '').lower() or 'deal' in (obj.message or '').lower():
                is_hh_deal = True

            if is_hh_deal:
                if role == 'restaurant':
                    return '/restaurant/dashboard/res_deals?tab=happy_hour_deals'
                elif role == 'admin':
                    return '/admin/dashboard/deals?tab=happy_hour_deals'
                else:
                    return '/dashboard/happy-hours'

            if role == 'restaurant':
                return '/restaurant/dashboard/res_happy-hours'
            elif role == 'admin':
                return '/admin/dashboard/happy-hours'
            else:
                return '/dashboard/happy-hours'

        elif obj.type == 'deal':
            if role == 'restaurant':
                return '/restaurant/dashboard/res_deals'
            elif role == 'admin':
                return '/admin/dashboard/deals'
            else:
                return '/dashboard/submitted-deals'

        elif obj.type == 'restaurant':
            if role == 'admin':
                return '/admin/dashboard/restaurants'
            elif role == 'restaurant':
                return '/restaurant/dashboard'
            else:
                return '/restaurants'

        return ''

