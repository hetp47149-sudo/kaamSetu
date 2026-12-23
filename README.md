# KaamSetu — AI-Powered Home Maintenance & Local Service Platform

KaamSetu is a full-stack web application that connects customers with local service professionals and service partners. It is designed to support service discovery, booking workflows, provider operations, and administrative management from one platform.

## Technology Stack

- **Frontend:** HTML5, CSS3, JavaScript
- **Backend:** Python, Django
- **Database:** MySQL
- **Real-time features:** Django Channels / WebSockets
- **Other integrations:** Optional map and AI services configured through environment variables

## Main Modules

- Customer registration, login, and service browsing
- Service provider and partner workflows
- Service booking and status management
- Admin panel and operational reports
- Notifications and support features
- Live tracking and AI-assisted diagnosis features (where configured)

## Project Structure

```text
KaamSetu/
├── admin_panel/          # Admin panel application and templates
├── backend/              # Django project, apps, templates, and static assets
│   ├── manage.py
│   ├── accounts/
│   ├── bookings/
│   ├── core/
│   └── ...
├── docs/                 # Project documentation
├── scripts/              # Utility and test scripts
├── .env.example          # Environment variable template (no real secrets)
├── .gitignore
└── requirements.txt
```

## Local Setup

### 1. Requirements

Install:
- Python 3.10 or newer
- MySQL / MariaDB (XAMPP can be used)
- Git (optional, for cloning)

### 2. Clone the repository

```bash
git clone https://github.com/hetp47149-sudo/kaamSetu.git
cd kaamSetu
```

### 3. Create and activate a virtual environment

```bash
python -m venv .venv
```

Windows:

```bat
.venv\Scripts\activate
```

macOS / Linux:

```bash
source .venv/bin/activate
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure environment variables

Copy `.env.example` to `.env` and update the values for your local setup. Set a new Django `SECRET_KEY`, database name/user/password, and any optional API credentials you use.

**Never commit `.env` or real passwords, API keys, OAuth secrets, or private user documents.**

### 6. Create the database

Start MySQL / MariaDB and create a database named `kaamsetu` (or use the database name configured in `.env`).

### 7. Run migrations and start the server

```bash
cd backend
python manage.py migrate
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser.

Some optional features (such as maps, email OTP, or AI diagnosis) require their own API credentials and configuration. The application can be explored locally without publishing those credentials.

## Demo Data

The project includes a Django management command for creating sample/demo records:

```bash
python manage.py seed_demo_data
```

Use demo accounts only in a local development environment. Change or remove demo credentials before deploying the application publicly.

## Security Notes

- `.env`, virtual environments, Python cache files, generated static files, and uploaded media are excluded from this repository.
- Do not upload real customer documents, identity proofs, database dumps, or production credentials.
- Configure production security settings before deployment (`DEBUG=False`, secure secret key, allowed hosts, HTTPS, and appropriately restricted API keys).

## License

No license has been specified for this repository. All rights remain with the project owner unless a license is added.
