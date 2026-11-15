from django.db import models
from django.conf import settings
from django.utils import timezone

class Notification(models.Model):
    TYPE_CHOICES = [
        ('order', 'order'),
        ('deal', 'deal'),
        ('happy_hour', 'happy_hour'),
        ('favourite', 'favourite'),
        ('restaurant', 'restaurant'),
        ('feedback', 'feedback'),
        ('system', 'system'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    type = models.CharField(
        max_length=20,
        choices=TYPE_CHOICES,
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    # Optional links
    related_order = models.ForeignKey(
        'orders.Order',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications',
    )
    related_deal = models.ForeignKey(
        'deals.Deal',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications',
    )
    related_happy_hour = models.ForeignKey(
        'happy_hours.HappyHour',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications',
    )
    related_restaurant = models.ForeignKey(
        'restaurants.Restaurant',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='notifications',
    )
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read']),
            models.Index(fields=['type']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"{self.user.email} - {self.title} ({self.type})"

    def mark_read(self):
        self.is_read = True
        self.read_at = timezone.now()
        self.save(update_fields=['is_read', 'read_at'])

    @property
    def status(self):
        return "read" if self.is_read else "unread"


class DeviceToken(models.Model):
    PLATFORM_CHOICES = [
        ('android', 'Android'),
        ('ios', 'iOS'),
        ('web', 'Web'),
    ]
    TOKEN_PROVIDER_CHOICES = [
        ('expo', 'Expo Push Service'),
        ('fcm', 'Firebase Cloud Messaging'),
        ('apns', 'Apple Push Notification Service'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='devices',
    )
    registration_id = models.CharField(max_length=512, unique=True)
    platform = models.CharField(max_length=20, choices=PLATFORM_CHOICES, default='android')
    token_provider = models.CharField(
        max_length=20,
        choices=TOKEN_PROVIDER_CHOICES,
        default='expo',
    )
    device_name = models.CharField(max_length=150, blank=True, default='')
    app_version = models.CharField(max_length=50, blank=True, default='')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['user', 'is_active']),
            models.Index(fields=['registration_id']),
            models.Index(fields=['token_provider', 'is_active']),
        ]

    def __str__(self):
        return f"{self.user.email} - {self.platform}/{self.token_provider} ({self.registration_id[:16]}...)"


class ExpoPushTicket(models.Model):
    """
    Stores Expo push receipt tickets returned by https://exp.host/--/api/v2/push/send
    for subsequent delivery verification and dead-token pruning via /--/api/v2/push/getReceipts.
    """
    ticket_id = models.CharField(max_length=255, db_index=True)
    device_token = models.ForeignKey(
        DeviceToken,
        on_delete=models.CASCADE,
        related_name='expo_tickets',
    )
    notification = models.ForeignKey(
        Notification,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='expo_tickets',
    )
    status = models.CharField(max_length=50, default='ok')
    error_message = models.TextField(blank=True, default='')
    details = models.JSONField(default=dict, blank=True)
    is_processed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['ticket_id']),
            models.Index(fields=['is_processed']),
            models.Index(fields=['created_at']),
        ]

    def __str__(self):
        return f"Ticket {self.ticket_id} ({self.status}) - Processed: {self.is_processed}"

