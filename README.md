# AHBS — Anand Hall Booking System

Admin-only hall booking system with the website served directly from the repository root.

## Website
https://asfakvahora.github.io/ahbs.github.io/

- Admin ID: `admin`
- Demo password: `Demo@123`
- GitHub Pages source: `main` → `/(root)`.
- Login: `login.html`. Desktop: `index.html`. Mobile: `mobile.html`.
- The demo uses public sample records. Its browser login is not production authentication.
- The Pages preview cannot persist database writes or publish social posts.

## Full Django application
All server code is preserved in `backend/`: models, permissions, sessions, migrations,
booking/payment workflows, social studio, tests and deployment files.

```sh
cd backend
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py runserver
```

See `backend/DEPLOY.md` and `backend/UI_UPDATE.md` for production setup.
For explicit development-only demo login, set `DEBUG=True` and
`DEMO_LOGIN_ENABLED=True`, then run `python manage.py create_demo_admin`.

No database, uploaded media, production credentials or API tokens are included.
