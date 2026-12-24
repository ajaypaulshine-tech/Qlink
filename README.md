# Strata

A production-quality **Punch-In / Punch-Out Attendance Management** and **Accounts** SaaS product: a **React + Vite + TypeScript** frontend talking to the **FastAPI** backend in `backend/`.

---

## Overview

Strata manages employee attendance from physical biometric punch devices. The frontend provides a complete multi-tenant dashboard for Super Admins, Company Admins, and HR users to monitor and manage workforce attendance in real-time.

Every screen reads and writes through the REST API under `/api/v1`. There is no in-browser demo data.

---

## Tech Stack

| Tool | Purpose |
|------|---------|
| React 18 | UI framework |
| Vite 8 | Build tool |
| TypeScript 5 (strict) | Type safety |
| React Router 7 | Client-side routing (pages lazy-loaded per route) |
| TanStack Query 5 | Server-state management |
| Axios | HTTP client for the backend API |
| React Hook Form | Form state |
| Zod | Schema validation |
| Tailwind CSS 3 | Styling |
| Lucide React | Icons |
| Recharts | Charts |
| date-fns | Date utilities |
| Zustand | Global auth + UI state |
| ESLint + Prettier | Code quality |

---

## Dark Mode

A sun / moon button in the top bar (and on the login page) switches between light and dark mode.

- The first visit follows your operating-system setting; once you choose a theme it is remembered (`localStorage`, key `attendanceiq-theme`)
- The theme is applied before the app renders, so there is no flash of the wrong theme
- Colours are CSS variables (`src/styles/globals.css`) consumed by the Tailwind palette, so components need no `dark:` classes. Use the existing tokens (`bg-card`, `bg-surface-*`, `text-surface-*`, `brand-*`, `success-*`…) and both themes work automatically
- Use `bg-card` (not `bg-white`) for panels and dropdowns. For a surface that must stay dark in both themes use an untokenised colour such as `bg-slate-900` or `bg-[#020617]`
- Charts read their neutral colours from `useChartTheme()` (`src/components/charts/useChartTheme.ts`)

---

## Getting Started

### Prerequisites

- Node.js 18+
- npm 9+

### Installation

```bash
git clone <repo-url>
cd Qlink
npm install
npm run dev
```

The app will be available at `http://localhost:5173`

### Running the backend

The API lives in `backend/` (FastAPI + Oracle + Redis, default `http://localhost:8000`). See `backend/README.md` for the full setup. Locally:

```bash
# Redis running, and the Oracle wallet unzipped into backend/oracle-wallet/
cd backend
cp .env.example .env    # set ORACLE_*, JWT_SECRET, BOOTSTRAP_ADMIN_EMAIL, BOOTSTRAP_ADMIN_PASSWORD
uv sync
uv run python -m src.db.oracle.apply_ddl   # creates the tables
uv run python main.py   # http://localhost:8000/docs
```

---

## Deploying to Cloud Run

The root `Dockerfile` builds one image: the backend, serving the built frontend. Oracle is the only database.

Set these on the Cloud Run service (keep the secret ones in Secret Manager):

| Variable | Value |
|---|---|
| `APP_ENV` | `prod` |
| `ORACLE_USER`, `ORACLE_PASSWORD`, `ORACLE_WALLET_PASSWORD` | database sign-in and wallet password |
| `ORACLE_DSN` | the whole `(description=...)` text of the `_tp` entry in the wallet's `tnsnames.ora` |
| `ORACLE_WALLET_DIR` | `/wallet` |
| `JWT_SECRET` | a long random string |
| `REDIS_URL` | your Redis |
| `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` | the first Super Admin |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEYS`, `EMBEDDING_ENABLED=false` | Arabic item-name suggestions |

Mount the wallet's `ewallet.pem` from Secret Manager at `/wallet/ewallet.pem`; no other wallet file is needed.
Create the tables once from your machine: `cd backend && uv run python -m src.db.oracle.apply_ddl`.

Uploaded logos are written to the container's disk, which Cloud Run discards when it restarts.

---

## First Sign-in

There are no built-in accounts. On its first start the backend creates one Super Admin from `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` in `backend/.env` (only when no Super Admin exists yet). Sign in with it, then create companies, their Admin users, and everything else from the app.

---

## Environment Variables

Copy `.env.example` to `.env` and configure:

```env
VITE_API_BASE_URL=http://localhost:8000/api/v1
VITE_APP_NAME=Strata
VITE_APP_VERSION=1.0.0
```

---

## Folder Structure

```
src/
├── app/
│   ├── App.tsx                   # Root component
│   ├── providers/                # React Query, Toast providers
│   └── router/                   # Routes, ProtectedRoute, RoleRoute
│
├── components/
│   ├── ui/                       # Reusable primitives (Button, Input, etc.)
│   ├── common/                   # PageHeader, ErrorPages
│   ├── layout/                   # Sidebar, Topbar, AppLayout, role layouts
│   ├── charts/                   # Recharts wrappers
│   ├── tables/                   # DataTable with sort/pagination
│   └── feedback/                 # EmptyState, ErrorState, Toast
│
├── config/
│   ├── permissions.ts            # Role-based permissions map
│   └── navigation.ts             # Per-role nav items
│
├── features/                     # Feature modules (self-contained)
│   ├── auth/                     # Login, auth service, hooks
│   ├── dashboard/                # Super Admin / Admin / HR dashboards
│   ├── companies/                # Company CRUD
│   ├── sub-companies/            # Sub company CRUD
│   ├── devices/                  # Device management + allocation
│   ├── users/                    # Admin/HR user management
│   ├── employees/                # Employee CRUD + detail page
│   ├── shifts/                   # Shift configuration
│   ├── holidays/                 # Holiday calendar
│   ├── attendance/               # Daily + monthly attendance + detail
│   ├── reports/                  # Daily/monthly/employee/multi reports
│   ├── configuration/            # Company settings + sub-modules
│   └── activity-logs/            # Audit trail (Super Admin)
│
├── services/
│   ├── api/                      # HTTP services, one per feature (Accounts under api/accounts/)
│   ├── index.ts                  # Platform + Time services
│   └── accounts.ts               # Accounts services
│
├── store/
│   ├── authStore.ts              # Auth state (Zustand)
│   └── uiStore.ts                # Sidebar + UI state (Zustand)
│
├── types/                        # Shared TypeScript interfaces
├── utils/                        # Date, formatters, attendance calc
├── lib/                          # axios instance, queryClient, utils
└── styles/
    └── globals.css               # Tailwind base + design tokens
```

---

## Architecture

### Data Flow

```
Page Component
    ↓
TanStack Query Hook (useEmployees, useAttendance, etc.)
    ↓
Service Layer (src/services/api: employeeService, attendanceService, etc.)
    ↓
REST API (backend/, /api/v1)
```

Page components never call `axios` directly. They only consume hooks, which call the services exported from `src/services/index.ts` and `src/services/accounts.ts`.

---

## Role System

Four roles with strictly enforced permissions:

### SUPER_ADMIN
- Platform-wide access
- Manage companies, sub companies, devices, allocations
- Create Admin and HR users
- View audit logs
- Device lifecycle: add, edit, allocate, **re-allocate, deallocate**, allocation history and per-device punch log

### SUPER_ADMIN_VIEWER ("Super Admin (Read-only)")
- Sees everything a Super Admin sees (dashboard, companies, sub companies, devices, users, activity logs) but **cannot change anything** — no create, edit, deactivate, allocate or delete
- Created only by a Super Admin from **Users → Add User → Role: Super Admin (Read-only)**; platform-level, so it has no company or sub company
- No My Profile page: Super Admin roles do not get edit profile or change password in the UI

### ADMIN
- Scoped to one company. Companies own no employees — **sub-companies do** — so Admin works across *all* of the company's sub-companies and can narrow to one with the topbar sub-company selector
- Full HR functionality across every sub-company: employees, shifts, holidays, attendance (including manual entries), reports
- Forms that create data ask which sub-company it belongs to (pre-selected when one is chosen in the topbar)
- Approves or rejects HR's attendance-correction and leave requests; requests Admin raises are auto-approved
- Create and manage HR and Accountant users
- Read-only view of the company's punch devices, with detail page and punch log

### HR
- Scoped to one sub-company
- Manage employees, shifts, holidays, attendance
- Raise regularization, missing-punch and leave requests (Admin approves)
- Generate and export reports
- Configure sub-company settings

### ACCOUNTANT
- Scoped to one company, with no sub company
- Sees only the Accounts section (sales, purchases, banking, inventory, accounting, reports) and their own profile; every other page shows "unauthorized" and the backend refuses every other API
- Created by an Admin (or a Super Admin) from **Users → Add User → Role: Accountant**

Permissions are centralized in `src/config/permissions.ts`. Route guards use `RoleRoute`. Never use `if (role === 'ADMIN')` directly in components — use `hasPermission()`.

---

## Modules and Features

The platform is sold as modules: **Time Management** (this app) and **Accounts** (planned). A Super Admin chooses, per company, which modules and which features inside them the company can use: **Companies > a company > Modules**.

- Time Management features: Attendance, Requests, Leaves, Reports, Devices. Dashboard, shifts, holidays and attendance settings follow the module switch itself.
- A feature works only when its module and the feature are both on.
- When something is off, it disappears from the sidebar and in-page buttons, and opening an old link shows "not enabled for your organisation, contact your administrator". The backend rejects the call too, so a switched-off feature cannot be reached through the API either.
- Super Admin roles are never restricted. Changes are recorded in the activity log.
- The catalogue lives in `src/config/modules.ts`. To ship Accounts: add its features there, remove `comingSoon`, wrap its routes with `gated(...)` in the router, and tag its nav items with `features` / `module`.

## Attendance Engine

Attendance is derived, not stored: the backend (`backend/src/app/api/attendance/engine.py`) computes status, late, early-out and **overtime** from raw punches using the company's attendance settings (Configuration → Attendance Settings) and the shift.

- **Manual entries** are merged *with* the day's device punches (never replace them) and can be edited or deleted from the attendance detail page
- **Requests**: Regularization, Missing punch, Leave. HR raises, Admin approves, and the approved request is applied as a manual entry or `ON_LEAVE` days. Each company sets its yearly leave allowance (casual, sick, earned) in Configuration → Attendance Settings; the defaults are 12 / 10 / 15 and unpaid leave has no limit
- Changing attendance settings or shift timings recomputes history

---

## Adding a New Feature

1. Create `src/features/<feature>/` with subfolders: `api/`, `components/`, `hooks/`, `pages/`, `services/`, `types/`
2. Define types in `types/<feature>.ts`
3. Add the backend endpoints in `backend/src/app/api/<feature>/`, then the HTTP service in `src/services/api/<feature>.service.ts` and export it from `src/services/index.ts`
4. Create TanStack Query hooks in `features/<feature>/hooks/`
5. Build page components in `features/<feature>/pages/`
6. Add routes in `src/app/router/index.tsx`
7. Add nav item in `src/config/navigation.ts` if needed

---

## Commands

```bash
npm run dev        # Start dev server (http://localhost:5173)
npm run build      # Production build
npm run preview    # Preview production build
npm run lint       # Run ESLint
npm run format     # Run Prettier
```

---

## Notes

- Authentication uses JWTs from `/auth/login`, stored in localStorage and sent by the axios interceptor.
- All data lives in Oracle through the backend; nothing is kept in the browser apart from the session, theme and UI preferences.
- **Exports are simulated**: the buttons wait briefly and show a toast, but no file is produced yet.
- Each page is its own lazy-loaded chunk, so the login screen only downloads the shell.
- Tenancy and write rules are enforced by the backend, not only in the UI. Admin is limited to their company and HR to their sub company; an out-of-scope id reads as "not found".
- Any successful mutation marks all queries stale (`lib/queryClient.ts`), because records carry derived data (counts, names, computed attendance).
- Logging out clears the query cache and the Admin's sub-company selection.
