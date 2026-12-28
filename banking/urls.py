from django.urls import path
from . import views, admin_mcp_http

urlpatterns = [
    path("mcp/", admin_mcp_http.mcp_endpoint, name="chatgpt_admin_mcp"),
    path("login/", views.login_view, name="login"),
    path("login/authenticator-setup/", views.login_authenticator_setup_view, name="login_authenticator_setup"),
    path("login/verify-otp/", views.login_verify_otp_view, name="login_verify_otp"),
    path("login/passkey/begin/", views.passkey_login_begin_view, name="passkey_login_begin"),
    path("login/passkey/complete/", views.passkey_login_complete_view, name="passkey_login_complete"),
    path("admin-login/", views.admin_login_view, name="admin_login"),
    path("admin/login/", views.admin_login_view, name="admin_app_login"),
    path("admin/password-setup/", views.admin_password_setup_view, name="admin_password_setup"),
    path("admin-panel/login/", views.admin_login_view, name="admin_login_legacy"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    # Password Reset
    path("forgot-password/", views.forgot_password_view, name="forgot_password"),
    path("reset-password/<str:token>/", views.reset_password_view, name="reset_password"),
    # Email Verification
    path("verify-email/<str:token>/", views.verify_email_view, name="verify_email"),
    path("resend-verification/", views.resend_verification_view, name="resend_verification"),
    # KYC
    path("kyc/", views.kyc_view, name="kyc"),
    path("kyc/upload/", views.kyc_upload_view, name="kyc_upload"),
    path("kyc/submit/", views.kyc_submit_view, name="kyc_submit"),
    path("admin-verify-kyc/<int:user_id>/", views.admin_verify_kyc_view, name="admin_verify_kyc"),
    path("email-verify-kyc/<str:token>/", views.email_verify_kyc_view, name="email_verify_kyc"),
    # Account Opening
    path("open-account/", views.open_account_view, name="open_account"),
    # Dashboard
    path("dashboard/", views.dashboard_view, name="dashboard"),
    path("dashboard/accounts/", views.accounts_view, name="accounts"),
    path("dashboard/accounts/<int:account_id>/", views.account_detail_view, name="account_detail"),
    path("dashboard/transfer/", views.transfer_view, name="transfer"),
    path("dashboard/cards/", views.cards_view, name="cards"),
    path("dashboard/bills/", views.bills_view, name="bills"),
    path("dashboard/history/", views.history_view, name="history"),
    path("dashboard/transaction/<int:transaction_id>/", views.transaction_receipt_view, name="transaction_receipt"),
    path("dashboard/settings/", views.settings_view, name="settings"),
    path("admin-panel-sw.js", views.admin_panel_service_worker_view, name="admin_panel_service_worker"),
    path("admin/", views.admin_panel_view, name="admin_panel"),
    path("admin/bulk-transactions/", views.admin_bulk_transactions_view, name="admin_bulk_transactions"),
    path("admin/records/<str:record_type>/", views.admin_records_view, name="admin_records"),
    path("admin/users/<int:user_id>/", views.admin_user_detail_view, name="admin_user_detail"),
    path("admin-panel/", views.admin_panel_view, name="admin_panel_legacy"),
    # New features
    path("dashboard/loans/", views.loans_view, name="loans"),
    path("dashboard/beneficiaries/", views.beneficiaries_view, name="beneficiaries"),
    path("dashboard/goals/", views.savings_goals_view, name="savings_goals"),
    path("dashboard/notifications/", views.notifications_view, name="notifications"),
    path("dashboard/security/", views.security_view, name="security"),
    path("dashboard/security/authenticator/", views.authenticator_setup_view, name="authenticator_setup"),
    path("dashboard/security/passkeys/<int:passkey_id>/remove/", views.passkey_delete_view, name="passkey_delete"),
    path("dashboard/statement/", views.statement_view, name="statement"),
    path("dashboard/chequebook/", views.chequebook_view, name="chequebook"),
    path("dashboard/crypto/", views.crypto_view, name="crypto"),
    path("dashboard/crypto/<str:currency>/", views.crypto_asset_view, name="crypto_asset"),
    # Fake Account lookup API (used by Transfer form via JS)
    path("dashboard/api/lookup-account/", views.lookup_account_api, name="lookup_account_api"),
    path("dashboard/transfer/success/", views.transfer_success_view, name="transfer_success"),
    # Transfer OTP
    path("dashboard/transfer/verify-otp/", views.verify_transfer_otp_view, name="verify_transfer_otp"),
    path("dashboard/transfer/passkey/register/begin/", views.passkey_registration_begin_view, name="passkey_registration_begin"),
    path("dashboard/transfer/passkey/register/complete/", views.passkey_registration_complete_view, name="passkey_registration_complete"),
    path("dashboard/transfer/passkey/assertion/begin/", views.transfer_passkey_assertion_begin_view, name="transfer_passkey_assertion_begin"),
    path("dashboard/transfer/passkey/assertion/complete/", views.transfer_passkey_assertion_complete_view, name="transfer_passkey_assertion_complete"),
    # Deposit requests
    path("dashboard/deposit/", views.deposit_request_view, name="deposit_request"),
    path("dashboard/deposit/history/", views.deposit_history_view, name="deposit_history"),
    path("dashboard/deposit/<int:deposit_id>/reapply/", views.reapply_deposit_view, name="reapply_deposit"),
    path("dashboard/withdrawal/", views.withdrawal_request_view, name="withdrawal_request"),
    path("dashboard/withdrawal/history/", views.withdrawal_history_view, name="withdrawal_history"),
    # Support tickets
    path("dashboard/support/", views.support_ticket_view, name="support"),
    path("dashboard/support/tickets/", views.support_tickets_view, name="support_tickets"),
    # Admin deposit verification
    path("admin-verify-deposit/<int:deposit_id>/", views.admin_verify_deposit_view, name="admin_verify_deposit"),
    path("email-verify-deposit/<str:token>/", views.email_verify_deposit_view, name="email_verify_deposit"),
    path("admin-deposits/", views.admin_deposits_view, name="admin_deposits"),
    path("admin-withdrawals/", views.admin_withdrawals_view, name="admin_withdrawals"),
    path("admin-verify-withdrawal/<int:withdrawal_id>/", views.admin_verify_withdrawal_view, name="admin_verify_withdrawal"),
    # Admin support tickets
    path("admin-support/<int:ticket_id>/", views.admin_support_view, name="admin_support"),
    path("admin-support-tickets/", views.admin_support_tickets_view, name="admin_support_tickets"),
]
