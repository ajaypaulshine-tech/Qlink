# Strata Platform and Time Management: Backend API Specification

Version 1.0 · For the backend developer

This document covers everything outside the Accounts package: sign-in, the multi-company platform (companies, sub companies, users, devices, modules, activity log, dashboards) and the Time Management module (employees, shifts, holidays, departments, attendance, requests, leave, reports). The Accounts package is specified separately in [ACCOUNTS_API.md](ACCOUNTS_API.md); both documents share the conventions in section 2.

The API is implemented in `backend/` and the frontend calls it through `src/services/api/`. Where this document mentions "the mock", it means the in-browser prototype the rules were first written against; that prototype has been removed, and the backend is now the implementation. When a rule here and the backend disagree, raise it; do not silently pick one.

---

## 1. How integration works

1. The backend implements the endpoints in this document.
2. Each frontend service in `src/services/api/` calls them through `apiClient` (`src/lib/axios.ts`, base URL from `VITE_API_BASE_URL`). Pages and hooks only use those services.

| Frontend service (`src/services/api/`) | API resource |
|---|---|
| `auth.service.ts` | `/auth/*` |
| `company.service.ts` | `/companies`, `/sub-companies` |
| `user.service.ts` | `/users` |
| `device.service.ts` | `/devices` |
| `module.service.ts` | `/platform/companies/{id}/modules` |
| `activityLog.service.ts` | `/activity-logs` |
| `dashboard.service.ts` | `/dashboard/*` |
| `department.service.ts` | `/departments` |
| `shift.service.ts` | `/shifts` |
| `holiday.service.ts` | `/holidays` |
| `employee.service.ts` | `/employees` |
| `settings.service.ts` | `/attendance-settings` |
| `attendance.service.ts` | `/attendance/*`; the engine (section 9) is `backend/src/app/api/attendance/engine.py` |
| `manualAttendance.service.ts` | `/attendance/.../manual` |
| `leaveMark.service.ts` | `/attendance/.../leave-mark` |
| `request.service.ts` | `/requests`, `/leave-balances` |
| `report.service.ts` | `/reports/attendance` |
| (none: devices talk to the server) | `/device-gateway/*` (section 8) |

---

## 2. Conventions

### 2.1 Base URL and auth
- Base: `/api/v1`.
- Every request carries `Authorization: Bearer <JWT>`. A `401` signs the user out in the frontend.
- The token identifies the user, their role, `company_id` and (for HR) `sub_company_id`. **Tenant scoping comes from the token, never from the request.** Query parameters such as `companyId` or `subCompanyId` may only *narrow* results inside the caller's scope.

### 2.2 Roles
| Role | Scope | Summary |
|---|---|---|
| `SUPER_ADMIN` | Platform | Manages companies, sub companies, devices, Admin and HR users, company modules. Reads everything. |
| `SUPER_ADMIN_VIEWER` | Platform | Read-only Super Admin. **Every non-GET request returns `403 READ_ONLY_ACCOUNT`.** Only a `SUPER_ADMIN` creates one; it is never tied to a company. |
| `ADMIN` | One company (all its sub companies) | Runs the company: employees, shifts, holidays, attendance, approves requests, HR users, configuration. Can narrow every screen to one sub company. |
| `HR` | One sub company | Day-to-day attendance work in their own sub company. Raises requests; cannot approve them. |
| `ACCOUNTANT` | One company | Works only in the Accounts package (see ACCOUNTS_API.md 2.2). Every other endpoint returns `403`, except their own `/auth/*` and reading their company's modules and logo. Created by an Admin or Super Admin. |

### 2.3 Permission matrix
| Permission | SUPER_ADMIN | VIEWER | ADMIN | HR |
|---|---|---|---|---|
| Companies: view | ✓ | ✓ | own | |
| Companies: create, update, activate/deactivate | ✓ | | | |
| Sub companies: view | ✓ | ✓ | own company | |
| Sub companies: create, update, activate/deactivate | ✓ | | | |
| Devices: view | ✓ | ✓ | allocated to own company | |
| Devices: create, update, allocate, deallocate | ✓ | | | |
| Users (Admin, HR, Accountant): view | ✓ | ✓ | HR and Accountants of own company | |
| Users: create, update | ✓ (any role except `SUPER_ADMIN`) | | HR and Accountants of own company only | |
| Employees: view, create, update | view only | view only | ✓ | ✓ |
| Shifts, holidays, departments, attendance settings: manage | view only | view only | ✓ | ✓ |
| Attendance: view, manual entries, leave marks | view only | view only | ✓ | ✓ |
| Requests: view, create | | | ✓ | ✓ |
| Requests: approve / reject | | | ✓ | |
| Reports: generate | | | ✓ | ✓ |
| Activity log | ✓ | ✓ | | |
| Company modules: change | ✓ | | | |

"own" means inside the scope in 2.2. Anything outside scope returns **404**, never 403, so ids from other tenants reveal nothing (`assertInScope` in the mock).

### 2.4 Module and feature gate
A Super Admin switches product modules and their features on or off per company (section 4.6). Time Management endpoints check the caller's company:

| Endpoints | Required |
|---|---|
| `/shifts`, `/holidays`, `/attendance-settings` writes | module `time` on |
| `/attendance/*` (daily, monthly, detail, manual entries) | feature `time.attendance` |
| `/requests` of type `REGULARIZATION`, `MISSING_PUNCH` | feature `time.requests` |
| `/requests` of type `LEAVE`, `/leave-balances`, leave marks | feature `time.leaves` |
| `/reports/attendance` | feature `time.reports` |
| `/devices/*` for company users | feature `time.devices` |

`GET /requests` returns only the request types whose feature is on; it fails only when both are off. Super Admin roles are not subject to the gate.

Failure: `403` with `code: "FEATURE_DISABLED"` and message `"<Feature name> is not enabled for your organisation. Contact your administrator."`. The frontend shows this page when a user opens an old link to a switched-off feature.

### 2.5 Dates, times and time zones
- Dates: `YYYY-MM-DD`. Times of day: `HH:mm` (24 h).
- Each sub company has a `timezone` (IANA, e.g. `Asia/Kolkata`, `Asia/Kuwait`). **An attendance date is the calendar date in the sub company's time zone.** "Today" for validation (no future dates) is also the sub company's today.
- Punch times are returned as **local date-times of the sub company without offset**: `2026-12-11T09:05:00`. Audit timestamps (`createdAt`, `updatedAt`, `reviewedAt`, ...) are ISO 8601 UTC.

### 2.6 Errors
```json
{ "message": "Cannot delete \"General Shift\": 12 active employees are on it. Move them to another shift first.",
  "code": "SHIFT_IN_USE",
  "fields": { "shiftId": "..." } }
```
| HTTP | When |
|---|---|
| 400 | Validation failed (`fields` optional) |
| 401 | Missing or invalid token |
| 403 | `READ_ONLY_ACCOUNT`, `FEATURE_DISABLED`, `FORBIDDEN` (e.g. HR approving a request) |
| 404 | Not found **or outside the caller's scope** |
| 409 | Business conflict: duplicate code, request not pending, shift in use, etc. |

`message` must be a complete sentence a user can act on; the frontend shows it in a toast as is. The mock's messages (quoted below) are the reference wording.

### 2.7 Lists
Paginated lists return
```json
{ "data": [], "total": 0, "page": 1, "pageSize": 10, "totalPages": 0 }
```
and accept `page` (default 1), `pageSize` (default 10, max 200), `search`, `status`, `sortBy`, `sortDir` (`asc` | `desc`). **Sorting happens before paging**, over the whole filtered set. `sortBy` is a field name of the returned object. Endpoints marked "array" return a plain JSON array.

### 2.8 Status toggles
The mock exposes `toggle...Status(id)`. The API takes the target status instead, so retries are safe: `PATCH /<resource>/{id}/status` with `{ "status": "ACTIVE" | "INACTIVE" }`. The frontend adapter sends the opposite of the current status.

### 2.9 Uniqueness
Unique checks are case-insensitive and ignore surrounding spaces. Message: `<Label> "<value>" is already in use` (409, `code: "DUPLICATE"`).

### 2.10 Activity log
Every write records an activity entry (section 4.7): who, role, action, module, target, details, company, IP, time. Each endpoint below names its action and module.

---

## 3. Auth

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/auth/login` | `{ email, password }` | `{ token, user }` |
| GET | `/auth/me` | | `user` (used on reload) |
| POST | `/auth/logout` | | `204` (invalidate the token) |
| POST | `/auth/change-password` | `{ currentPassword, newPassword }` | `204` |

`user`: `{ id, email, firstName, lastName, role, companyId, companyName, subCompanyId, subCompanyName, isActive }`.

Login rules (in this order):
1. Unknown email or wrong password: `401 "That email and password don't match. Check them and try again."` (same message for both).
2. User `INACTIVE`: `403 "Your account is switched off. Ask your administrator to turn it back on."`
3. User's company or sub company `INACTIVE`: `403 "Your company's workspace is paused. Ask your administrator to reactivate it."`

Email match is case-insensitive and trimmed. Change password: wrong current password `400 "Current password is incorrect"`; same as current `400 "New password must be different from the current one"`. Log `UPDATED · Users · Own password`. Super Admin roles have no profile page and do not use this endpoint.

Store passwords with a modern hash (argon2id or bcrypt). Rate-limit `/auth/login`.

---

## 4. Platform endpoints

### 4.1 Companies
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/companies` | Super Admin roles | Paginated. Filters `search` (name, code), `status`. |
| GET | `/companies/{id}` | Super Admin roles; Admin (own) | |
| POST | `/companies` | SUPER_ADMIN | Log `CREATED · Companies`. Creates default modules (4.6). |
| PATCH | `/companies/{id}` | SUPER_ADMIN | Partial update. Log `UPDATED`. |
| PATCH | `/companies/{id}/status` | SUPER_ADMIN | Log `ACTIVATED` / `DEACTIVATED`. Deactivating locks out every user of the company at next login. |

Company: `{ id, name, code, registrationNumber, email, phone, address, city, state, country, logoUrl?, status, subCompanyCount, deviceCount, employeeCount, createdAt, updatedAt }`.
- Body (create / update): `name, code, registrationNumber, email, phone, address, city, state, country, status`.
- `code` unique across the platform ("Company code").
- The three counts are **derived live** (sub companies, devices currently allocated, employees), not stored.

### 4.2 Sub companies
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/sub-companies` | Super Admin roles; Admin (own company) | Paginated. Filters `companyId`, `search` (name, code), `status`. |
| GET | `/companies/{companyId}/sub-companies` | as above | Array, used by selectors. |
| GET | `/sub-companies/{id}` | as above; HR (own) | |
| POST | `/sub-companies` | SUPER_ADMIN | Log `CREATED · Sub Companies`. |
| PATCH | `/sub-companies/{id}` | SUPER_ADMIN | Log `UPDATED`. |
| PATCH | `/sub-companies/{id}/status` | SUPER_ADMIN | Log `ACTIVATED` / `DEACTIVATED`. |

SubCompany: `{ id, companyId, companyName, name, code, email, phone, address, city, state, country, logoUrl?, status, timezone, workingDays, employeeCount, deviceCount, hrCount, createdAt, updatedAt }`.
- `workingDays`: array of `MONDAY` ... `SUNDAY`. Default `MONDAY` to `FRIDAY`.
- `code` unique across the platform ("Sub company code").
- **A sub company cannot move to another company**: a different `companyId` on update is `409 "A sub company cannot be moved to another company"`.
- Counts derived live (`hrCount` = HR users of this sub company).
- Changing `workingDays` does not rewrite existing employees' `weeklyOff`; it is the default for employees created or moved later.

### 4.3 Users (Admin and HR accounts)
| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/users` | Super Admin roles; Admin (HR of own company) | Paginated. Filters `companyId`, `subCompanyId`, `role`, `status`, `search` (name, email, username). |
| GET | `/users/{id}` | as above | |
| POST | `/users` | SUPER_ADMIN; ADMIN (HR only) | Log `CREATED · Users`. |
| PATCH | `/users/{id}` | as below | Log `UPDATED`. |
| PATCH | `/users/{id}/status` | as below | Log `ACTIVATED` / `DEACTIVATED`. |

AppUser: `{ id, firstName, lastName, fullName, email, phone, username, role, companyId?, companyName?, subCompanyId?, subCompanyName?, status, lastLogin?, createdAt, updatedAt }`. **The password is never returned.**

Create body: `{ firstName, lastName, email, phone, username, password, role, companyId?, subCompanyId?, status }`.

Rules:
- `email` and `username` unique: `"A user with this email already exists"` / `"... username already exists"`.
- Only a `SUPER_ADMIN` may create or promote to `SUPER_ADMIN_VIEWER`: `"Only a Super Admin can create a read-only Super Admin"`. A viewer has no company or sub company (ignore any sent).
- An `ADMIN` may only create HR users in their own company: `"Admins can only create HR users for their own company"`. HR requires `subCompanyId`, which must belong to that company.
- Who may edit or (de)activate a user (`canManageUser`): never yourself (that is the profile page), never a `SUPER_ADMIN` account; a `SUPER_ADMIN` may manage anyone else; an `ADMIN` only HR users of their own company. Otherwise `403 "You cannot change this user"`.
- `companyName` / `subCompanyName` are read from the live company records.
- On update, a `password` field is ignored (passwords change only via `/auth/change-password`).

### 4.4 Devices
Biometric punch devices are owned by the platform and **allocated** to one sub company at a time.

| Method | Path | Who | Notes |
|---|---|---|---|
| GET | `/devices` | Super Admin roles; Admin (allocated to own company) | Paginated. Filters `companyId`, `subCompanyId`, `status`, `search` (device id, name, serial). |
| GET | `/devices/unallocated` | SUPER_ADMIN | Array of spare devices. |
| GET | `/devices/{id}` | as list | |
| POST | `/devices` | SUPER_ADMIN | Registers a spare device (`UNALLOCATED`). Log `CREATED · Devices`. |
| PATCH | `/devices/{id}` | SUPER_ADMIN | Log `UPDATED`. |
| POST | `/devices/{id}/allocate` | SUPER_ADMIN | `{ companyId, subCompanyId, notes? }`. Log `ALLOCATED`. |
| POST | `/devices/{id}/deallocate` | SUPER_ADMIN | `{ reason? }`. Log `DEALLOCATED`. |
| GET | `/devices/{id}/allocations` | as list | Allocation history, newest first. |
| GET | `/devices/allocations` | Super Admin roles | All allocations (optional `deviceId`). |
| GET | `/devices/{id}/stats` | as list | `{ punchesToday, punchesLast7Days, uniqueEmployeesToday, lastPunch? }` |
| GET | `/devices/{id}/punch-logs` | as list | Paginated. `startDate`, `endDate`, `search`, `sortBy` (default `punchTime` desc). |

Device: `{ id, deviceId, name, modelNumber, serialNumber, macAddress, firmwareVersion, ipAddress, status, companyId?, companyName?, subCompanyId?, subCompanyName?, lastSeen?, lastPunch?, allocatedAt?, createdAt, updatedAt }`.
- `status`: `ONLINE`, `OFFLINE`, `UNALLOCATED`, `MAINTENANCE`. Online/offline come from device heartbeats (section 8).
- `deviceId`, `serialNumber`, `macAddress` unique.

DeviceAllocation: `{ id, deviceId, deviceName, companyId, companyName, subCompanyId, subCompanyName, allocatedBy, allocatedAt, deallocatedAt?, isActive, notes?, deallocatedBy?, deallocationReason? }`.

Allocation rules:
- Company and sub company must both be `ACTIVE` and the sub company must belong to the company (`"Select an active company"`, `"Select an active sub company"`, `"The sub company does not belong to the selected company"`).
- Allocating to the sub company it already has: `409 "Device is already allocated to this sub company"`.
- Re-allocation closes the previous active allocation (`deallocatedAt`, `deallocatedBy`, reason `"Re-allocated to another sub company"`), so history is kept.
- A spare device becomes `ONLINE` on allocation; an already allocated device keeps its health status.
- Deallocate: not allocated is `409 "Device is not allocated"`. Closes the active allocation, clears company and sub company, sets `UNALLOCATED`.
- **Company users see only their own slice**: an Admin's punch logs and stats include only punches of their company's employees, and allocation history only allocations to their company. Manual entries never appear in device punch logs.

### 4.5 Device punch logs
DevicePunchLog: `{ id, employeeId, employeeCode, employeeName, punchTime, punchType, subCompanyId }`. `punchType` is `IN` or `OUT` (section 8.3).

### 4.6 Company modules
Specified in [ACCOUNTS_API.md section 3.2](ACCOUNTS_API.md). Summary:
- `GET /platform/companies/{companyId}/modules` (Super Admin roles any company; company users own company, else 404).
- `PUT` same path, `SUPER_ADMIN` only (`"Only a Super Admin can change modules"`).
- Body `{ "time": { "enabled": true, "features": { "time.requests": false } }, "accounts": { ... } }`. A feature is on when its module is on and the feature is not explicitly `false`.
- New companies: Time on (all features), Accounts off.
- Log every change with a readable diff.

### 4.7 Activity log
| Method | Path | Who |
|---|---|---|
| GET | `/activity-logs` | Super Admin roles |

Filters: `module`, `action`, `role`, `userId`, `companyId`, `startDate`, `endDate`, `search`, paging, `sortBy` (default `date` desc).

ActivityLog: `{ id, date, userId, userName, userRole, action, module, target, targetId?, details, ipAddress, companyId? }`.
- `action`: `CREATED`, `UPDATED`, `DELETED`, `ACTIVATED`, `DEACTIVATED`, `ALLOCATED`, `DEALLOCATED`, `APPROVED`, `REJECTED`, `CANCELLED`.
- Modules used: `Companies` (including module changes, target `<Company>: modules`), `Sub Companies`, `Users`, `Devices`, `Employees`, `Configuration` (departments and attendance settings), `Shifts`, `Holidays`, `Attendance`, `Requests`, `Accounts`.
- The log is append-only. `companyId` lets a company's detail page show only its own activity.

### 4.8 Dashboards
| Method | Path | Who |
|---|---|---|
| GET | `/dashboard/super-admin` | Super Admin roles |
| GET | `/dashboard/admin?subCompanyId=` | ADMIN (whole company, or one sub company) |
| GET | `/dashboard/hr` | HR (own sub company) |

Super Admin: `{ totalCompanies, activeCompanies, totalSubCompanies, totalEmployees, totalUsers, totalDevices, onlineDevices, offlineDevices, companyTrend: [{ month: "Jul", companies }] (last 6 months, cumulative), deviceStatus: [{ name, value, color }], topCompanies: [{ id, name, employees, subCompanies }] (top 5 by employees), recentActivity: [{ id, action, module, target, userName, date }] (latest 6) }`.

Admin: `{ totalEmployees, presentToday, absentToday, lateToday, totalSubCompanies, totalDevices, attendanceTrend: [{ date: "Mon", present, absent, late }] (last 7 days), departmentDistribution: [{ name, value, color }], departmentAttendance: [{ dept, present, total }] }`.

HR: `{ totalEmployees, presentToday, absentToday, lateToday, earlyOut, missingPunch, onLeave, holiday, weeklyAttendance: [...] (same shape as attendanceTrend), departmentAttendance, recentAttendance: AttendanceRecord[] }`.

"Present" on every dashboard means **attended at all**: `PRESENT + LATE + EARLY_OUT`. Colours may be left to the frontend; returning them is optional.

---

## 5. Organisation setup (Time Management)

### 5.1 Departments
Company-wide (shared by all sub companies).

| Method | Path | Notes |
|---|---|---|
| GET | `/departments?companyId=` | Array. Company users get their own company; Super Admin roles pass `companyId`. |
| GET | `/departments/{id}` | |
| POST | `/departments` | `{ name, description?, status }`. Log `CREATED · Configuration`. |
| PATCH | `/departments/{id}` | Log `UPDATED`. |
| PATCH | `/departments/{id}/status` | |
| DELETE | `/departments/{id}` | Log `DELETED`. |

- Name unique per company: `"A department named \"<name>\" already exists."`.
- Employees reference the department. The mock stores the **name** on the employee and renames carry through; the backend should store `department_id` and return the name (decision D3).
- Deleting a department that employees are in: return `409` (the mock allows it; see D3).

### 5.2 Shifts
Per sub company.

| Method | Path | Notes |
|---|---|---|
| GET | `/shifts?subCompanyId=&companyId=` | Array, in scope. |
| GET | `/shifts/{id}` | |
| POST | `/shifts` | Module `time`. Log `CREATED · Shifts` (details: start and end time). |
| PATCH | `/shifts/{id}` | Recompute derived fields. |
| PATCH | `/shifts/{id}/status` | |
| DELETE | `/shifts/{id}` | |

Shift: `{ id, name, startTime, endTime, breakStartTime?, breakEndTime?, gracePeriodMinutes, minimumWorkingHours?, isOvernight, totalWorkMinutes, status, companyId, subCompanyId, createdAt, updatedAt }`.
- Body: `name, startTime, endTime, breakStartTime?, breakEndTime?, gracePeriodMinutes, minimumWorkingHours?, status, subCompanyId`.
- **Derived, never sent:**
  - `isOvernight`: end is earlier than start.
  - `totalWorkMinutes`: end minus start (rolling past midnight) minus the break.
  - `companyId`: taken from the sub company.
- `minimumWorkingHours` (whole hours) only matters when the company's flexible timing is on (5.5).
- A shift that **active employees are on** cannot be deleted or deactivated: `409 "Cannot delete \"<name>\": <n> active employees are on it. Move them to another shift first."` (same with "deactivate").

### 5.3 Holidays
Per sub company.

| Method | Path | Notes |
|---|---|---|
| GET | `/holidays?subCompanyId=&year=&companyId=` | Array, sorted by date. |
| POST | `/holidays` | `{ name, date, description?, status, subCompanyId }`. Module `time`. Log `CREATED · Holidays`. |
| PATCH | `/holidays/{id}` | `year` recomputed from `date`. |
| DELETE | `/holidays/{id}` | |

Holiday: `{ id, name, date, description?, status, companyId, subCompanyId, year, createdAt, updatedAt }`. Only `ACTIVE` holidays affect attendance.

### 5.4 Employees
| Method | Path | Notes |
|---|---|---|
| GET | `/employees` | Paginated. Filters `companyId`, `subCompanyId`, `department`, `shiftId`, `status`, `search` (name, code, email). |
| GET | `/sub-companies/{id}/employees` | Array, used by pickers. |
| GET | `/employees/{id}` | |
| POST | `/employees` | Log `CREATED · Employees`. |
| PATCH | `/employees/{id}` | Log `UPDATED`. |
| PATCH | `/employees/{id}/status` | |
| PUT | `/employees/{id}/shift` | `{ shiftId }` |

Employee: `{ id, employeeCode, firstName, lastName, fullName, email, phone, dateOfBirth, address, avatarUrl?, department, designation, employeeType, joiningDate, status, companyId, companyName, subCompanyId, subCompanyName, shiftId, shiftName, weeklyOff, deviceId?, createdAt, updatedAt }`.

Create body: `{ employeeCode, firstName, lastName, email, phone, dateOfBirth, address, department, designation, employeeType, joiningDate, status, subCompanyId, shiftId, weeklyOff? }`. `employeeType`: `FULL_TIME`, `PART_TIME`, `CONTRACT`, `INTERN`.

Rules:
- `employeeCode` and `email` unique ("Employee code", "Email"); see D4 for the scope.
- `subCompanyId` required and in scope: `"Select a sub company for this employee"`.
- `shiftId` required: `"Select a shift for this employee"`. Unknown: `"Selected shift not found"`. **Must belong to the same sub company**: `"Shift does not belong to the selected sub company"`.
- `weeklyOff` defaults to the days the sub company does **not** work. Moving an employee to another sub company recomputes it, unless `weeklyOff` is sent.
- `companyId` comes from the sub company. `employeeCode` is the identity enrolled on the punch devices (section 8).
- HR may only create employees in their own sub company.

### 5.5 Attendance settings
Per company.

| Method | Path | Notes |
|---|---|---|
| GET | `/attendance-settings` | Defaults when never saved. |
| PUT | `/attendance-settings` | Module `time`. Log `UPDATED · Configuration`. |

```json
{ "lateGracePeriodMinutes": 15, "earlyOutThresholdMinutes": 15, "minimumWorkingHoursEnabled": false,
  "overtimeThresholdMinutes": 30, "overtimeEnabled": true, "autoAbsent": false,
  "casualLeaveDays": 12, "sickLeaveDays": 10, "earnedLeaveDays": 15 }
```
Values shown are the defaults. The three leave fields are each employee's yearly allowance (0 to 366); a leave request beyond what is left returns `409`, and unpaid leave has no limit. Changing settings, a shift's timings or an employee's shift **changes how past days are computed** (the mock recomputes history). See D6.

---

## 6. Attendance (feature `time.attendance`)

### 6.1 Records
AttendanceRecord (one per employee per date):
```
{ id, employeeId, employeeCode, employeeName, department, designation, date,
  shiftId, shiftName, shiftStartTime, shiftEndTime,
  firstPunchIn?, lastPunchOut?, punchRecords: PunchRecord[],
  workingMinutes, breakMinutes, lateMinutes, earlyOutMinutes, overtimeMinutes,
  status, companyId, subCompanyId, subCompanyName?,
  isManual?, manualReason?, manualSource?, manualBy?, manualAt?,
  leaveType?, leaveRequestId?, leaveSource?, leaveReason?, leaveMarkedBy?, leaveMarkedAt? }
```
- `status`: `PRESENT`, `ABSENT`, `LATE`, `EARLY_OUT`, `INCOMPLETE` (missing punch), `HOLIDAY`, `WEEKLY_OFF`, `ON_LEAVE`.
- `manualSource`: `MANUAL`, `REGULARIZATION`, `MISSING_PUNCH`. `leaveSource`: `DIRECT` (leave mark) or `REQUEST`.
- PunchRecord: `{ id, employeeId, employeeCode, employeeName, deviceId, deviceName, punchTime, punchType, companyId, subCompanyId, date }`. Manual punches have `deviceId: "MANUAL"`, `deviceName: "Manual Entry"`.

### 6.2 Endpoints
| Method | Path | Query | Response |
|---|---|---|---|
| GET | `/attendance/daily` | `date` (required), `subCompanyId`, `department`, `status`, `search` (name, code) | `{ records, stats }` sorted by employee code |
| GET | `/attendance/monthly` | `month`, `year`, `subCompanyId`, `department`, `employeeId` | AttendanceRecord[] sorted by date, then code |
| GET | `/attendance/employees/{employeeId}` | `month`, `year` | AttendanceRecord[] for one employee |
| GET | `/attendance/employees/{employeeId}/days/{date}` | | AttendanceRecord or `404` |

`stats` (daily): `{ total, present, absent, late, earlyOut, missingPunch, onLeave, holiday, weeklyOff, overtimeMinutes }`, where `present = PRESENT + LATE + EARLY_OUT` and `missingPunch = INCOMPLETE`.

**Complete months for one employee**: with `employeeId`, the monthly endpoint must return a row for every day of the month from the employee's first day (later of `joiningDate` and record creation) up to today. Days with no data are `WEEKLY_OFF`, `HOLIDAY` or `ABSENT`; no rows for future days.

**Daily list completeness**: every active employee in scope has a row for the date (`ABSENT` when there is nothing), so absentees are visible. See D7 for days before an employee joined.

### 6.3 Manual entries
HR and Admin can enter punches for a day by hand. One manual entry per employee per day.

| Method | Path | Body |
|---|---|---|
| GET | `/attendance/employees/{id}/days/{date}/manual` | returns `{ employeeId, date, entries, reason, source, by, at }` or `404` |
| POST | same | `{ punches: [{ punchIn, punchOut }], reason }` |
| PUT | same | same body; replaces the entry (keeps its `source`) |
| DELETE | same | day reverts to device data |

`punchIn` / `punchOut` are `HH:mm` or `""` (only one side known). Rules:
- Date not in the future (`"Cannot enter attendance for a future date"`) and not before joining (`"Date is before the employee joined"`).
- At least one time: `"At least one punch time is required"`.
- POST when an entry exists: `409 "This day already has a manual entry. Open it from the attendance detail page and edit it instead."`. PUT / DELETE without one: `404 "No manual entry exists for this day"`.
- **Manual punches are added to the device punches for that day; they never replace them.** The day is then recomputed (section 9) and `isManual` set.
- An OUT earlier than or equal to its IN in the same pair is the next day (overnight).
- Saving a manual entry removes a `DIRECT` leave mark on that day.
- Log `CREATED` / `UPDATED` / `DELETED · Attendance`, target `<Name> (<code>) - <date>`.

### 6.4 Leave marks (feature `time.leaves`)
A one-step way to turn an **absent** day into pre-approved leave, without a request. It does not use leave balances.

| Method | Path | Body |
|---|---|---|
| POST | `/attendance/employees/{id}/days/{date}/leave-mark` | `{ leaveType, reason }` |
| DELETE | same | |

- Only a day currently `ABSENT`: `409 "Only a day currently marked Absent can be flagged as leave"`.
- Not future, not before joining; reason at least 5 characters (`"Please provide a reason (min 5 characters)"`).
- The day becomes `ON_LEAVE` with `leaveSource: "DIRECT"`.
- DELETE only undoes a `DIRECT` mark: `409 "This leave came from an approved request and cannot be undone here"`. The day reverts to `ABSENT`.
- Log `APPROVED` and `CANCELLED · Attendance`.

---

## 7. Requests and leave

### 7.1 Requests
| Method | Path | Who |
|---|---|---|
| GET | `/requests` | ADMIN, HR (in scope) |
| POST | `/requests` | ADMIN, HR |
| POST | `/requests/{id}/review` | ADMIN only |
| POST | `/requests/{id}/cancel` | ADMIN, HR |

Filters: `subCompanyId`, `status`, `type`, `employeeId`, `date` (requests covering that date), `search`. Sorted newest first. Only types whose feature is on are returned (2.4).

AttendanceRequest: `{ id, type, status, employeeId, employeeCode, employeeName, department, companyId, subCompanyId, subCompanyName, date, endDate?, punches?, leaveType?, leaveDays?, reason, requestedBy, requestedById, requestedByRole, requestedAt, reviewedBy?, reviewComment?, reviewedAt? }`.
- `type`: `REGULARIZATION`, `MISSING_PUNCH`, `LEAVE`. `status`: `PENDING`, `APPROVED`, `REJECTED`, `CANCELLED`. `leaveType`: `CASUAL`, `SICK`, `EARNED`, `UNPAID`.

Create body: `{ type, employeeId, date, endDate?, punches?, leaveType?, reason }`.

**Validation, all types:** reason at least 5 characters; `date` not before joining; employee in scope; feature of the type on.

**Corrections (`REGULARIZATION`, `MISSING_PUNCH`):**
- Not a future date (`"Cannot correct attendance for a future date"`).
- At least one punch time (`"Enter at least one punch time"`).
- No other `PENDING` request of the same type for the same employee and date (`"A pending request already exists for this employee and date"`).
- `MISSING_PUNCH` only for a day that is `INCOMPLETE` (`"This day has no missing punch. Use a regularization request instead."`).

**Leave:**
- `leaveType` required.
- `endDate` defaults to `date`, and may not be earlier (`"End date cannot be before start date"`).
- The span may not exceed 60 days (`"Leave cannot span more than 60 days"`).
- `leaveDays` = working days in the range: days that are not the employee's weekly off and not an active holiday of their sub company. Zero is `"Selected dates fall entirely on weekly offs or holidays"`.
- No overlap with the employee's other `PENDING` or `APPROVED` leave (`"This overlaps an existing leave request for the employee"`).
- Cannot cover a day the employee has punches on (`"The employee has attendance on <dates>. Leave cannot cover days they worked."`).
- **Balance** (not for `UNPAID`): per calendar year the leave touches, days requested must be at most quota minus approved minus pending (`"Only <n> day(s) of casual leave remaining for <year>"`). Leave across New Year is charged to each year separately.

**Auto-approval:** a request raised by an `ADMIN` is approved immediately (`reviewedBy` = the Admin, comment `"Auto-approved (raised by Admin)"`). HR requests start `PENDING`.

**Review** `{ decision: "APPROVED" | "REJECTED", comment }`:
- Only `ADMIN`: `403 "Only an Admin can approve or reject requests"`.
- Must be `PENDING`: `409 "Request is already <status>"`.
- Reject needs a comment of at least 3 characters (`"A comment is required to reject"`).
- Log `APPROVED` / `REJECTED · Requests`.

**Applying an approved request** (same transaction as the approval):
- **Leave:** each working day in the range that the employee did not work becomes `ON_LEAVE` (`leaveSource: "REQUEST"`, `leaveRequestId`). A manual entry on a day wins over leave.
- **Correction:** becomes a manual entry for the day (6.3) with `source` = the request type and reason `"<Type> approved: <reason>"`.

**Cancel:**
- HR may withdraw only requests they raised (`"You can only withdraw requests you raised"`), and only while `PENDING`.
- An `ADMIN` may cancel any `PENDING` request in scope, and may also **revoke an approved leave**. That removes its `ON_LEAVE` days, which revert to computed status, with comment `"Leave revoked"`.
- Anything else: `409 "Only pending requests can be cancelled"`.
- Log `CANCELLED · Requests`.

### 7.2 Leave balances
`GET /leave-balances?year=&subCompanyId=&search=` (feature `time.leaves`). Active employees in scope, sorted by code:
```json
{ "employeeId": "...", "employeeCode": "EMP-1001", "employeeName": "...", "department": "...",
  "subCompanyId": "...", "subCompanyName": "...", "year": 2026,
  "balances": { "CASUAL": { "total": 12, "used": 2, "pending": 1 },
                "SICK":   { "total": 10, "used": 0, "pending": 0 },
                "EARNED": { "total": 15, "used": 0, "pending": 0 },
                "UNPAID": { "used": 0, "pending": 0 } } }
```
`used` = approved leave days charged to that year, `pending` = pending ones. `total` is the company's yearly allowance from attendance settings (5.5), and `null` for unpaid leave; see D8.

---

## 8. Device gateway (backend only, no frontend screen)

Punches reach the platform from the biometric devices. The frontend only reads the results, so the protocol is the backend's choice; these are the requirements.

### 8.1 Device authentication
A device authenticates by its `serialNumber` plus a per-device secret issued at registration (or the vendor protocol's equivalent). Punches from an **unallocated** device, or a device allocated to an **inactive** sub company, are stored but not applied to attendance.

### 8.2 Endpoints (suggested)
| Method | Path | Purpose |
|---|---|---|
| POST | `/device-gateway/heartbeat` | Updates `lastSeen`, `ipAddress`, `firmwareVersion`; device becomes `ONLINE`. |
| POST | `/device-gateway/punches` | Batch of `{ employeeCode, punchTime (device local), verifyMode? }`. |

- Mark a device `OFFLINE` when no heartbeat for 5 minutes (D9). Never change a `MAINTENANCE` device automatically.
- Punch uploads must be **idempotent**: the same employee, device and timestamp is stored once. Devices resend after reconnecting.
- Match `employeeCode` within the device's current sub company. Unknown codes are stored as unmatched for review.
- Update `lastPunch` on the device.

### 8.3 IN / OUT
Many devices do not send a reliable direction. The mock alternates **IN, OUT, IN, OUT** in time order within the attendance day. Use the device's flag when it is reliable, otherwise alternate (D10). Duplicate taps within 1 minute count once.

### 8.4 Which day a punch belongs to
A punch belongs to the attendance date on which its shift started. For overnight shifts, punches after midnight up to the shift end (plus a buffer, D11) belong to the previous date.

---

## 9. Attendance engine (core rules)

The mock's `utils/attendance.ts → calculateAttendance` and `attendanceEngine.ts` are the reference. Compute per employee per date.

### 9.1 What decides a day, in order
1. **Manual entry** for the day: device punches plus manual punches, computed by 9.2. `isManual: true`.
2. Else **approved leave** (request or direct mark): `ON_LEAVE`.
3. Else **device punches** exist: computed by 9.2.
4. Else the day is the employee's **weekly off**: `WEEKLY_OFF`.
5. Else an **active holiday** of the employee's sub company: `HOLIDAY`.
6. Else `ABSENT`.

Punches on a weekly off or holiday are computed by 9.2 (D5).

### 9.2 Computing from punches
Inputs: shift (`startTime`, `endTime`, `isOvernight`, `gracePeriodMinutes`, `minimumWorkingHours`) and company settings.

1. Sort punches by time.
2. No `IN` at all: `INCOMPLETE` (only `lastPunchOut` set).
3. `lateMinutes` = max(0, minutes from shift start to first IN, minus grace). **Grace is the shift's `gracePeriodMinutes`**; the company `lateGracePeriodMinutes` is only the fallback when a shift has none.
4. `workingMinutes` = sum of each IN followed directly by an OUT. `breakMinutes` = gaps between one pair's OUT and the next pair's IN.
5. Last punch is an `IN` (no closing OUT): `INCOMPLETE`, with `firstPunchIn`, working and late minutes kept; early-out and overtime 0.
6. Shift end = `endTime` on the date, or the next date when `isOvernight`.
7. `earlyOutMinutes` = max(0, minutes from last OUT to shift end, minus `earlyOutThresholdMinutes`).
8. Overtime: `m` = minutes from shift end to last OUT (if positive). `overtimeMinutes = m` when `overtimeEnabled` and `m >= overtimeThresholdMinutes`, else 0. (The whole `m` counts, not just the part above the threshold.)
9. Status:
   - **Flexible timing** (`minimumWorkingHoursEnabled` and the shift has `minimumWorkingHours > 0`): late and early-out against the shift are ignored, `lateMinutes = 0`, `earlyOutMinutes` = shortfall against the minimum (minimum × 60 minus working minutes, not below 0). Status `EARLY_OUT` when short, else `PRESENT`.
   - Otherwise: `LATE` if `lateMinutes > 0`, else `EARLY_OUT` if `earlyOutMinutes > 0`, else `PRESENT`.
10. `firstPunchIn` = first IN, `lastPunchOut` = last OUT.

### 9.3 Storage advice
Store raw punches, manual entries and leave marks; derive day records. Either compute on read or keep a materialised `attendance_day` table that is **recomputed** when punches, manual entries, leave, the employee's shift, the shift's timings, holidays, weekly off or company settings change. History must reflect current rules (see D6).

---

## 10. Reports (feature `time.reports`)

`POST /reports/attendance` returns the file (`Content-Disposition: attachment; filename=...`).

| `type` | Body | Limits |
|---|---|---|
| `DAILY` | `{ date, department?, subCompanyId?, format }` | date not in future |
| `MONTHLY` | `{ month, year, department?, subCompanyId?, format }` | month not in future |
| `EMPLOYEE` | `{ employeeIds: [id], month, year, format }` | one employee |
| `MULTI_EMPLOYEE` | `{ employeeIds, startDate, endDate, format }` | 1 to 100 employees, range at most 92 days, not in future |

`format`: `EXCEL` (.xlsx), `PDF`, `CSV`. File names: `daily_attendance_YYYYMMDD.<ext>`, `monthly_attendance_YYYY_MM.<ext>`, `attendance_<type>_report_<yyyyMMdd_HHmmss>.<ext>`.

Suggested content (confirm with the client, D12):
- **Daily:** one row per employee: code, name, department, shift, first in, last out, working, late, early out, overtime, status.
- **Monthly:** one row per employee: present, absent, late, early-out, leave, holiday, weekly-off days, total working and overtime hours, plus a day-by-day status grid.
- **Employee:** the employee's days for the month with all columns and totals.
- **Multi-employee:** the employee report per employee over the range.

Large reports may run asynchronously (`202` plus a download link); the frontend currently expects a synchronous download. The frontend's daily and monthly forms collect a department that the mock call does not pass yet; it will be sent at integration.

---

## 11. Decisions assumed (confirm before build)

| # | Decision |
|---|---|
| D1 | Status changes use `PATCH .../status` with the target status instead of a toggle. |
| D2 | Out-of-scope ids return 404, never 403. |
| D3 | Employees reference departments by id; deleting a department with employees returns 409 (the mock allows it). |
| D4 | `employeeCode` unique per company, `email` unique per company. The mock checks both platform-wide; per company allows the same person code in two tenants. |
| D5 | Punches on a weekly off or holiday are computed as a normal working day. Whether those hours are all overtime is for the client to confirm. |
| D6 | Changing shift timings, an employee's shift or settings recomputes past days (as the mock does). Alternative: freeze days older than a lock date. Payroll users usually want a lock. |
| D7 | No rows before an employee's first day (later of joining date and record creation). |
| D8 | Leave quotas are a per-company setting (attendance settings, default 12 casual / 10 sick / 15 earned per calendar year). Open: per-employee overrides and carry-forward rules, if needed. |
| D9 | A device is `OFFLINE` after 5 minutes without a heartbeat. |
| D10 | Punch direction alternates IN, OUT within a day unless the device sends a reliable flag. |
| D11 | Overnight shift punches belong to the start date, up to shift end plus 4 hours. |
| D12 | Report layouts are as suggested in section 10 until the client supplies formats. |
| D13 | `autoAbsent` in settings is stored but has no effect in the mock. Proposed: when on, a day with no punches becomes `ABSENT` after shift end; when off, today stays blank until the day ends. |

---

## 12. Acceptance checks for the backend

1. A `SUPER_ADMIN_VIEWER` gets `403 READ_ONLY_ACCOUNT` on every non-GET endpoint.
2. An Admin requesting another company's employee, shift, request or attendance day gets `404`. HR requesting another sub company's data gets `404`.
3. With `time.requests` off and `time.leaves` on, `GET /requests` returns only leave requests, and `POST` of a regularization returns `403 FEATURE_DISABLED`.
4. Deactivating a company prevents its users from signing in, with the organisation-inactive message.
5. Allocating a device to a new sub company closes the old allocation and keeps it in history. The old company's Admin no longer sees the device.
6. A shift 09:00 to 18:00 with 10 min grace: first IN 09:12, last OUT 18:00 gives `LATE`, `lateMinutes: 2`.
7. Overnight shift 22:00 to 06:00: IN 22:00, OUT 06:45 next morning, overtime on with threshold 30 gives `PRESENT`, `overtimeMinutes: 45`, all on the start date.
8. Flexible timing on, shift minimum 8 h: IN 11:00, OUT 18:30 gives `EARLY_OUT` with `earlyOutMinutes: 30` and `lateMinutes: 0`.
9. HR raises a 3-day casual leave over a weekend (2 working days): `leaveDays: 2`, `PENDING`, balance shows `pending: 2`. Admin approves: both days `ON_LEAVE`, balance `used: 2`. Admin revokes: both days back to computed status.
10. A missing-punch request for a day that is not `INCOMPLETE` returns 409. An approved one adds the punch to the device punches and the day recomputes.
11. Uploading the same punch batch twice from a device stores each punch once.
12. Every write produces exactly one activity log entry with the caller, role and company.
