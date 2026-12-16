# Anand Hall · Admin Studio

This is the complete Django project, extended for internal owners, managers and staff.
There is no customer-facing portal or public registration.

## Apply this update
1. Back up the existing database and media directory.
2. Install the unchanged requirements.txt dependencies.
3. Run `python manage.py migrate` (accounts + workspace migrations).
4. Run `python manage.py collectstatic --noinput` and restart your Django service.
5. If using the supplied nginx configuration, reload it after deployment; video uploads
   need the updated 105 MB body limit. The app limits individual social media to 100 MB.

No existing bookings, payments, expenses or users are deleted by the migrations.
The new permission fields preserve existing role defaults. Owners retain full access.

## Dashboard and analytics
- Modern ivory/olive/yellow admin layout, responsive navigation and persistent dark appearance.
- Cash flow, bookings, status, hall occupancy, event mix and expense category graphs.
- 3/6/12-month and hall filters, data tables, CSV export and 60-second visible-page refresh.
- Cash-basis figures: payments minus refunds by payment date; expenses by expense date.
- Bookings are counted by event start date. Occupancy deduplicates morning/evening slots
  over the next 30 days and excludes cancelled bookings and inactive halls.
- Hall filters show hall income; business expenses are not attributed to a single hall.
- Operational staff receive no financial chart payload. Collection queue links to bookings.
- Existing financial-year selector, event lists, reminders and reports remain available.

## Social studio
Instagram, Facebook, YouTube and WhatsApp drafts, captions, image/video uploads,
media previews, approval requests, scheduling, cancellation and draft duplication.
Duplicated drafts intentionally do not duplicate an uploaded file; attach the desired media.
Schedules use the existing venue timezone, Asia/Kolkata.

Connection setup stores non-secret business account identifiers and checklist progress.
It does not perform OAuth, validate a connection or authorize automatic posting.
No live provider integration, auto-publishing, engagement metrics or automatic token refresh
is claimed or enabled in this version. These require implementation and approved access.
WhatsApp Business messaging is distinct from WhatsApp Channel posting; Channel automation
support must be verified before implementation.

Approved schedules remain queued pending connection. Run `python manage.py process_social_queue`
to mark due items as needing connection. This command NEVER publishes to external platforms.
For manual publication, record an HTTPS post link for each selected platform. A post is
marked posted only after all selected platforms have been recorded. No credentials should
be placed in account notes. Uploaded media is login-protected, not a public provider URL.

## Team and access
- Owner-only team dashboard, profile/role links, per-user capability restrictions, social
  draft delegation, suspension, restoration and sign-out-all-devices.
- Roles are an access ceiling. Staff can receive social drafting access, but financial,
  destructive and publishing-approval capabilities require the existing manager role.
- Saving access changes invalidates Django sessions and increments a JWT access version.
  Previously issued access and refresh tokens remain invalid after restoration.
- Direct browser routes and REST API mutations are checked; the interface is not the
  security boundary. Owner self-revocation and API owner-account deletion are blocked.
- Access and social actions have an owner-only audit log. Existing booking history remains.
- JSON backup/restore includes social content, connection setup and audit records; keep
  backing up media separately as before. Existing users are unchanged by restore.

## Preview website
The private ChatGPT Site is a static visual preview built from the Django templates
with fictitious data. Graph period/hall filters, theme, menus and local media preview work.
Database writes, account access changes and social publication are disabled in that preview.
Run the Django project to use persistent management actions.

## Validation
151 tests passed in the final regression run. Django system checks passed and
no unapplied model changes were detected. Coverage includes existing booking/payment/report behavior,
access gates, revocation across web/JWT, social validation and lifecycle, analytics math,
backup roundtrip and protected role navigation. Desktop/mobile screens and chart filters
were visually inspected in the browser.

## AHBS branding and demo login
The sidebar and login show the supplied Anand Marriage Hall logo and the system
name AHBS — Anand Hall Booking System. GitHub Pages has a sample-only login
(ID `admin`, password `Demo@123`) implemented in browser JavaScript. It is not
a security boundary and does not protect confidential data.

For local Django demo access only, explicitly set DEBUG=True and
DEMO_LOGIN_ENABLED=True, then run `python manage.py create_demo_admin`.
The command refuses production mode and never overwrites an existing account.
Production continues to use normal Django authentication, PINs and role controls.
