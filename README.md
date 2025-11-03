# Performance Tracker (Flask)

A simple, modern Flask app to track employee attendance and production, with an admin dashboard showing charts, rankings, and top 3 performers.

## Features
- Employee and Admin login (separate roles)
- Employees: mark attendance, record production for the day
- Admin: dashboard with KPIs, 14-day chart, ranking, top 3 performers
- Admin: create/activate/deactivate employees
- Seed: quickly generate 50–100 employees (and more)

## Getting Started

### 1) Create and activate a virtual environment (Windows PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2) Install dependencies
```powershell
pip install -r requirements.txt
```

### 3) Run the app
```powershell
python app.py
```
Then open `http://127.0.0.1:5000` in your browser.

### Admin credentials
- Default admin code: `ADMIN`
- Default password: `admin123`

You can change these via environment variables before running:
```powershell
$env:ADMIN_CODE = "MYADMIN"
$env:ADMIN_PASSWORD = "supersecret"
$env:SECRET_KEY = "change-me"
```

### Seeding employees
On the Admin Dashboard, use the Seed Employees form to create N employees (default 50). Their default password is `password`.

## Notes
- Database is SQLite at `performance_tracker.db` in the project root by default.
- Passwords are securely hashed using Werkzeug.
- UI built with Bootstrap 5 and Chart.js.

## Project Structure
```
app.py
requirements.txt
static/
  css/styles.css
templates/
  base.html
  login.html
  employee_dashboard.html
  admin_dashboard.html
  admin_employees.html
```

