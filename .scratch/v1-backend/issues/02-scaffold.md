# 02 — Scaffold Django backend and React frontend

Status: ready
Blocked by: 01

## What

Create `backend/` (Django project name `cartsense`, SQLite, DRF, `django-cors-headers` only for dev) and `frontend/` (Vite + React + TypeScript, router, two route groups). Wire the dev proxy so `frontend` can call `/api` and `/auth` on Django without CORS pain.

## Done when

- `python backend/manage.py runserver` serves `/api/health`.
- `npm run dev` in `frontend` serves the app and proxies `/api`.
- `npm run build` plus `collectstatic` lets Django serve the built app at `/`.
- One command each documented in the README: backend dev, frontend dev.

## Notes

The Django settings package is `backend/cartsense/`, never `config/` — `config/config.yaml` already owns that name.
