# AHBS — Anand Hall Booking System

Anand Hall has separate customer and staff entry links.

## Website
- [Customer availability](https://asfakvahora.github.io/ahbs.github.io/customer/) uses a sample schedule with hall IDs, dates and slots only.
- [Staff dashboard](https://asfakvahora.github.io/ahbs.github.io/staff/) opens the existing demo login or dashboard.

- Admin ID: `admin`
- Demo password: `Demo@123`
- GitHub Pages source: `main` → `/(root)`.
- Login: `login.html`. Desktop: `index.html`. Mobile: `mobile.html`.
- The demo uses public sample records. Its browser login is not production authentication.
- The Pages preview cannot persist database writes or publish social posts.

## Full Django application
On Django, /customer/ opens the public availability search and /staff/ opens the protected dashboard. Existing routes and account roles still apply.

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
