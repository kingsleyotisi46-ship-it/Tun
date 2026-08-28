# Offshore FinTech Platform

A full-featured digital financial platform built with **Django 4.2** + **Tailwind CSS**, providing comprehensive offshore financial management and transaction services.

## ✨ Features

### 🔐 Authentication
- Login / Register / Logout with Django session auth
- Custom user model with role-based access (user/admin)

### 🏠 Dashboard
- Total balance across all accounts
- Monthly income vs expenses overview
- Credit score widget with rating
- Recent transactions feed
- Quick action buttons
- Active loans progress tracker
- Savings goals progress
- Upcoming bills reminder
- Unread notifications alert

### 💰 Accounts
- Multiple account types: Checking, Savings, Investment, Business
- Account status management (active/frozen/closed)
- Balance and available funds display
- Interest rate display
- Account opening date

### 💳 Cards
- Visa & Mastercard support
- Credit limit and utilization tracking
- Rewards points and cashback rate
- Freeze / Unfreeze card
- Card status badges (Active/Frozen/Blocked)
- Virtual card section

### 🏦 Loans (NEW)
- Apply for Personal, Home, Auto, Business, Education loans
- Real amortization-based monthly payment calculation
- Loan progress tracking (% repaid)
- Make loan repayments
- Available loan rates table
- Automatic disbursement to selected account

### 💸 Transfer
- Send money to others (with institution selection)
- Transfer between own accounts
- **Beneficiaries quick-transfer tab** (NEW)
- Recent transfers history

### 👥 Beneficiaries (NEW)
- Add/edit/delete saved transfer recipients
- Star/un-star favorite beneficiaries
- Favorites section with quick-transfer buttons
- Full beneficiaries table with last transfer date

### 📄 Bills & Pay
- Upcoming bills with due dates
- Pay bills from any account
- Add new billers
- Auto-pay management
- Payment history
- Bill categories (Utilities, Phone, Insurance, Subscriptions, etc.)

### 🎯 Savings Goals (NEW)
- Create goals with categories & target dates
- Visual progress bars with gradient card colors
- Add funds from any account
- Goal achievement celebration notifications
- Delete goals
- Stats: total saved, total target, goals achieved

### 📊 History
- Full transaction history
- **Advanced filters**: category, account, date range (NEW)
- **CSV export** (NEW)
- Results count display

### 📑 Statements (NEW)
- Monthly account statement viewer
- Account and month selector
- Credits/debits/net summary
- **Print-ready layout**
- **CSV download**

### 🔔 Notifications (NEW)
- Full notifications center
- Read/unread state with blue dot indicator
- Mark as read / Mark all as read
- Delete notifications
- Types: Transaction, Security, Loan, Card, Promotion, System

### 🔒 Security Center (NEW)
- Security score (out of 100)
- Two-Factor Authentication toggle
- Login alerts configuration
- Active sessions display
- **Full login history table** (device, browser, IP, location, status)

### 📋 Cheque Book (NEW)
- Request new cheque books (25/50/100 leaves)
- Delivery address form
- Tracking number generation
- Request status tracking with progress bar
- Request history

### ⚙️ Settings
- Profile update (name, phone, address)
- Password change
- Security toggles (2FA, Email/SMS alerts)
- Danger zone (close account)

### 👑 Admin Panel
- User management table with credit scores
- Total stats: users, accounts, transactions, deposits, loans
- Django admin dashboard link

## 🚀 Quick Start

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser  # Create your admin account
python manage.py runserver
```

Open [http://localhost:8000](http://localhost:8000)

### Optional: Load Demo Data (Development Only)
```bash
python manage.py seed_demo_data
```

## ☁️ Deploy to Render

The repository ships with a ready-to-use `render.yaml` (Infrastructure as Code). Follow these steps to go live:

### One-click via Blueprint (recommended)

1. Push this repository to GitHub (if not already there).
2. Log in to [Render](https://render.com) and click **New → Blueprint**.
3. Connect your GitHub account and select this repository.
4. Render reads `render.yaml` automatically — click **Apply**.
5. Wait for the build to finish (≈ 2–3 minutes). Render will:
   - Install Python dependencies
   - Run `collectstatic`, `migrate`, and `init_production`
   - Start the Gunicorn server
6. Once the deploy turns **Live**, click the URL shown (e.g. `https://offshorefintech.onrender.com`) to open the app.
7. **Important**: Login with the default admin credentials and change the password immediately:
   - Email: `admin@offshorefintech.com`
   - Password: Set privately during deployment; change it immediately after first login.

### Manual service setup (alternative)

1. In Render, click **New → Web Service** and connect your repo.
2. Set:
   | Field | Value |
   |---|---|
   | **Environment** | Python |
   | **Build Command** | `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate && python manage.py init_production` |
   | **Start Command** | `gunicorn offshorebank.wsgi:application --bind 0.0.0.0:$PORT` |
3. Under **Environment Variables**, add:
   | Key | Value |
   |---|---|
   | `DEBUG` | `False` |
   | `SECRET_KEY` | *(click "Generate")* |
   | `ALLOWED_HOSTS` | `.onrender.com` |
4. Click **Create Web Service**.

### ⚠️ Note on the database

The free tier uses an **ephemeral SQLite file** that is wiped on each redeploy. An admin account is automatically created on each deploy. For persistent data in production, attach a [Render PostgreSQL](https://render.com/docs/databases) database and set a `DATABASE_URL` environment variable.

## 🎭 Production Credentials

After deployment, an admin account is automatically created:

| Role  | Email                      | Password        | Note |
|-------|----------------------------|-----------------|------|
| Admin | admin@offshorefintech.com  | Set privately    | **Change password immediately after first login** |

For local development with demo data:
| Role  | Email                      | Password    |
|-------|----------------------------|-------------|
| User  | john@example.com           | password123 |
| Admin | admin@offshorefintech.com  | Set privately    |

*(Demo users only available if you run `python manage.py seed_demo_data`)*

## 📖 URL Structure

| URL | Page |
|-----|------|
| `/` | Landing page |
| `/health/` | Render health check |
| `/login/` | Sign in |
| `/register/` | Create account |
| `/dashboard/` | Main dashboard |
| `/dashboard/accounts/` | Bank accounts |
| `/dashboard/transfer/` | Money transfers |
| `/dashboard/cards/` | Cards management |
| `/dashboard/loans/` | Loans & apply |
| `/dashboard/bills/` | Bill payments |
| `/dashboard/beneficiaries/` | Saved recipients |
| `/dashboard/goals/` | Savings goals |
| `/dashboard/history/` | Transaction history |
| `/dashboard/statement/` | Account statements |
| `/dashboard/notifications/` | Notifications |
| `/dashboard/security/` | Security center |
| `/dashboard/chequebook/` | Cheque book |
| `/dashboard/settings/` | Account settings |
| `/admin-panel/` | Admin dashboard |
| `/admin/` | Django admin |
| `/about/`, `/personal/`, `/business/`, etc. | Public pages |

## 🛠️ Tech Stack

- **Backend**: Python 3.12 / Django 6.0
- **Frontend**: Tailwind CSS (via CDN), vanilla JS
- **Database**: SQLite (configurable)
- **Production**: Gunicorn + Whitenoise
- **Deploy**: Render.com
# Deployed 2026-03-20 01:51
