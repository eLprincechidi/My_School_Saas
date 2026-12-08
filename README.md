# School SaaS – multi-tenant school management (Django)

Each school signs up, gets its own subdomain (`greenfield.yourdomain.com`), and manages its own
students, classes, attendance, exams/results and fees. All schools share one database; every
school-owned table carries a `school` foreign key and every query is scoped by it.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser      # platform owner -> /admin/
python manage.py runserver
```
Open http://localhost:8000/signup/ to create a school. Browsers resolve `*.localhost`, so
`http://myschool.localhost:8000/` also works. On the bare domain the school comes from the
logged-in user; on a subdomain it comes from the host (a user from another school is logged out).

## Features
| Area | Who | What |
|---|---|---|
| Signup | public | Creates school + first admin, free plan |
| Students, classes, subjects | admin (teachers read) | CRUD, search, student profile (results, attendance %, fees) |
| Attendance | admin, teacher | Mark a class per day (Present/Absent/Late/Excused) |
| Exams & results | admin, teacher | Create exams per class, bulk-enter scores per subject, auto letter grades |
| Fees | admin, accountant | Invoices, part-payments, status (Unpaid/Partial/Paid/Overdue), outstanding total |
| Staff | admin | Create teachers/accountants with roles |
| Plans | platform | `School.plan` caps active students (free 50 / basic 300 / premium ∞) |

## Layout
- `tenants/` – `School`, `TenantModel` base, subdomain middleware, tenant-aware form + role mixins
- `accounts/` – custom `User` (school + role), school signup
- `school/` – domain models, `crud.py` view factory, attendance/results/payment views, tests
- `templates/` – plain server-rendered UI (light/dark, mobile friendly)

## Configuration (env vars)
`SECRET_KEY`, `DEBUG=0`, `ALLOWED_HOSTS=.yourdomain.com`, `BASE_DOMAIN=yourdomain.com`,
`SESSION_COOKIE_DOMAIN`, `TIME_ZONE`, and `DB_NAME/DB_USER/DB_PASSWORD/DB_HOST/DB_PORT` for Postgres
(`pip install psycopg[binary]`). Use a wildcard DNS record + wildcard TLS cert (`*.yourdomain.com`).

## Tests
`python manage.py test` – covers tenant isolation, roles, plan limits, subdomain handling, signup,
attendance and payments.

## Rules for extending
New school-owned model: inherit `TenantModel`, put `school` in unique constraints, filter every
queryset by `request.school`, and build forms from `TenantModelForm`. For a simple model, add a
`make_crud(...)` entry in `school/views.py`.

## Sensible next steps
Parent/student portals, timetable, report-card PDFs, SMS/email notices, online payments
(Paystack/Stripe) wired to `School.plan`, Postgres row-level security, audit log, Celery for bulk jobs.
Note: usernames are globally unique; switch to `(school, username)` auth if you need per-school usernames.
