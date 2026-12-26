# Email Setup — Offshore Bank (Fastmail)

## Sender and SMTP authentication
- Visible sender and internal notification mailbox: `support@offshorebank.us`
- SMTP host: `smtp.fastmail.com`
- Port: `465`
- SSL: enabled; STARTTLS: disabled.

Configure the Render service with:

```env
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.fastmail.com
EMAIL_PORT=465
EMAIL_USE_TLS=False
EMAIL_USE_SSL=True
EMAIL_HOST_USER=<the actual Fastmail account login>
EMAIL_HOST_PASSWORD=<app password generated for that exact Fastmail login>
DEFAULT_FROM_EMAIL=Offshore Bank <support@offshorebank.us>
ADMIN_EMAIL=support@offshorebank.us
SITE_URL=https://offshorebank.us
```

Important:
- `EMAIL_HOST_USER` must be the actual Fastmail account username used to sign in to Fastmail. If `support@offshorebank.us` is only an alias, use the primary Fastmail login instead.
- Generate the app password inside that same Fastmail account and use it only in Render's secret field for `EMAIL_HOST_PASSWORD`.
- Ensure `support@offshorebank.us` is configured as an allowed sending address/alias for that account.
- Never put the app password in GitHub or share it in chat.

## Domain authentication
Do not copy old Titan DNS values or guess MX, SPF, or DKIM records. In Fastmail's domain setup, retrieve the exact records for `offshorebank.us` and publish those values with the DNS provider. Avoid duplicate SPF records and do not replace existing MX records without confirming the intended mail-hosting migration.

## Delivery verification
1. Send a test message from Fastmail webmail using the `support@offshorebank.us` From address.
2. Check Fastmail's sent/activity or delivery information for the recipient.
3. Test a customer login OTP.
4. Inspect the received message's full headers for SPF, DKIM, and DMARC results.
5. Remember: a Django “accepted by SMTP” log means Fastmail accepted the submission; it does not prove final inbox delivery.

