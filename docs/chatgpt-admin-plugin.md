# Offshore Bank Admin — ChatGPT MCP integration

The private ChatGPT plugin connects to the existing Django application through
the Streamable HTTP MCP endpoint at `/mcp/`. It is not the Django admin login
and must never use an administrator's website password.

## Required Render configuration

Set `ADMIN_MCP_API_KEY` to a newly generated, high-entropy secret (at least
32 random bytes, URL-safe encoded). Keep it private. The plugin uses the
Authorization: Bearer header. Do not commit the key or place it in this file.

## Tools

- `search_customers`: search by name, email, username, phone, or account number.
- `get_customer_details`: view account balances, masked account numbers,
  recent transaction summaries, and loan statuses.
- `update_customer_profile`: edit first/last name, email, and phone only.
- `update_customer_controls`: update blocked, verified, and KYC status.
- `credit_virtual_account`: add a virtual ledger credit with a source label,
  reason, transaction record, notification, and request-idempotency marker.

All mutation tools require an explicit confirmation phrase and a reason.
The credit operation is limited to USD 10,000 per request and is not a real
money deposit. User deletion, password changes, OTP access, card PAN access,
and arbitrary SQL are not exposed.

## Deployment

The existing Render web service must start the ASGI entrypoint:
`uvicorn offshorebank.asgi:app --host 0.0.0.0 --port $PORT`.
The app continues to serve the Django website and health endpoint. The
`mcp` Python dependency is installed from requirements.txt.
