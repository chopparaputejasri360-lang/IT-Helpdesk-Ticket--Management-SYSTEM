# IT Helpdesk & Ticket Management System — Advanced Portfolio Project

A Flask application demonstrating Python, OOP, relational database design, SQLAlchemy, authentication, role-based access control, ticket workflows, SLA deadlines, activity auditing, dashboard analytics, email notifications, application logging, and automated tests.

## Implemented features
- User registration and login with Werkzeug password hashing
- Role-based access: standard users and admin
- CSRF protection on forms
- Ticket creation, admin assignment, priority and status workflow
- SLA target calculation based on priority
- Search and filter by keyword, status, priority and category
- Dashboard metrics and category/priority summaries
- Activity history for ticket changes
- Optional email notifications (SMTP configuration)
- Rotating application log file
- SQLite default; MySQL supported by changing `DATABASE_URL`
- Pytest test suite

## Windows + VS Code setup
Open this folder in VS Code. In the integrated terminal:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```

Open `http://127.0.0.1:5000`.

If PowerShell blocks activation, use:
```powershell
.venv\Scripts\activate.bat
```
or run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe app.py`.

## Demo administrator
- Email: `admin@helpdesk.local`
- Password: `ChangeMe@12345`

Change the demo password before using the app beyond local practice. New registrations are standard users; the demo admin is created automatically.

## Optional MySQL
Create an empty database first, then in PowerShell:
```powershell
$env:DATABASE_URL="mysql+pymysql://USERNAME:PASSWORD@localhost/helpdesk_db"
py app.py
```
Do not commit credentials.

## Optional email notifications
Set SMTP environment variables in PowerShell (example values only):
```powershell
$env:MAIL_SERVER="smtp.example.com"
$env:MAIL_PORT="587"
$env:MAIL_USE_TLS="true"
$env:MAIL_USERNAME="your-account"
$env:MAIL_PASSWORD="your-app-password"
$env:MAIL_DEFAULT_SENDER="your-account@example.com"
$env:MAIL_SUPPRESS_SEND="false"
py app.py
```
Without SMTP configuration, email sending is skipped and recorded in the application log.

## Run tests
```powershell
py -m pytest -q
```

## Important limitations
This is an educational portfolio project, not a production service desk. Before production deployment, add password reset and email verification, rate limiting, stronger admin provisioning, database migrations, backups, security review, deployment hardening, and monitoring. The demo admin credentials must be changed. Use HTTPS and a strong `SECRET_KEY` outside local development.
