from django.urls import path
from .views import (
    RegisterView,
    RestaurantRegisterView,
    VerifyOTPView,
    ResendOTPView,
    LoginView,
    LogoutView,
    GoogleAuthView,
    AppleAuthView,
    CookieTokenRefreshView,
    ProfileView,
    ChangePasswordView,
    DeleteAccountView,
    NotificationPreferenceView,
    SessionListView,
    SessionRevokeView,
    RevokeAllSessionsView,
    SessionCheckView,
    ReferralCodeView,
    RemoveAvatarView,
    ToggleTwoFactorView,
    UserStatsView,
    AdminUsersListView,
    AdminUserDeleteView,
    AdminUserSuspendView,
    AdminUserDetailView,
    AdminStaffListView,
    AdminStaffCreateView,
    AdminStaffDetailView,
    AdminStaffUpdateView,
    AdminStaffSuspendView,
    AdminStaffDeleteView,
    PointsRewardsSummaryView,
    PointsTransactionHistoryView,
    ReceiptScanUploadView,
    AdminReceiptScanListView,
    AdminVerifyReceiptScanView,
    PartnerListView,
    PartnerDetailView,
)

urlpatterns = [
    # Auth
    path("register/", RegisterView.as_view()),
    path("restaurant/register/", RestaurantRegisterView.as_view()),
    path("verify-otp/", VerifyOTPView.as_view()),
    path("resend-otp/", ResendOTPView.as_view()),
    path("login/", LoginView.as_view()),
    path("logout/", LogoutView.as_view()),
    path("google/", GoogleAuthView.as_view()),
    path("apple/", AppleAuthView.as_view(), name="apple-login"),
    path("token/refresh/", CookieTokenRefreshView.as_view()),

    # Profile
    path("profile/", ProfileView.as_view()),
    path("profile/update/", ProfileView.as_view()),
    path("avatar/remove/", RemoveAvatarView.as_view()),
    path("stats/", UserStatsView.as_view()),
    path("change-password/", ChangePasswordView.as_view()),
    path("delete-account/", DeleteAccountView.as_view()),
    path("referral-code/", ReferralCodeView.as_view()),

    # Rewards & Points
    path("rewards/summary/", PointsRewardsSummaryView.as_view()),
    path("rewards/history/", PointsTransactionHistoryView.as_view()),
    path("rewards/receipts/", ReceiptScanUploadView.as_view()),
    path("admin/receipts/", AdminReceiptScanListView.as_view()),
    path("admin/receipts/<int:pk>/verify/", AdminVerifyReceiptScanView.as_view()),

    # Settings
    path("2fa/toggle/", ToggleTwoFactorView.as_view()),
    path("notification-prefs/", NotificationPreferenceView.as_view()),
    path("session/check/", SessionCheckView.as_view()),
    path("sessions/", SessionListView.as_view()),
    path("sessions/revoke-all/", RevokeAllSessionsView.as_view()),
    path("sessions/<int:session_id>/revoke/", SessionRevokeView.as_view()),

    # Admin User Management (Regular users)
    path("admin/users/", AdminUsersListView.as_view()),
    path("admin/users/<int:pk>/", AdminUserDetailView.as_view()),
    path("admin/users/<int:pk>/delete/", AdminUserDeleteView.as_view()),
    path("admin/users/<int:pk>/suspend/", AdminUserSuspendView.as_view()),

    # Admin Staff / Employee Accounts Management (Super Admin only)
    path("admin/staff/", AdminStaffListView.as_view()),
    path("admin/staff/create/", AdminStaffCreateView.as_view()),
    path("admin/staff/<int:pk>/", AdminStaffDetailView.as_view()),
    path("admin/staff/<int:pk>/update/", AdminStaffUpdateView.as_view()),
    path("admin/staff/<int:pk>/suspend/", AdminStaffSuspendView.as_view()),
    path("admin/staff/<int:pk>/delete/", AdminStaffDeleteView.as_view()),

    # Partners Management (Public list, Super Admin CRUD)
    path("partners/", PartnerListView.as_view()),
    path("partners/<int:pk>/", PartnerDetailView.as_view()),
]