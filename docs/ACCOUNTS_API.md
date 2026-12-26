# Qlink Accounts Package: Backend API Specification

Version 1.0 · For the backend developer · Source of truth for BRD v1.0 (Qlink Accounts Package)

Sign-in, companies, users, company modules and Time Management are specified in [PLATFORM_TIME_API.md](PLATFORM_TIME_API.md), which shares the conventions in section 2.

The API is implemented in `backend/src/app/api/accounts/` and the frontend calls it through `src/services/api/accounts/`. Where this document mentions "the mock", it means the in-browser prototype the rules were first written against; that prototype has been removed, and the backend is now the implementation. When a rule here and the backend disagree, raise it; do not silently pick one.

---

## 1. How integration works

1. The backend implements the endpoints in this document.
2. Each frontend service in `src/services/api/accounts/` calls them through `apiClient` (`src/lib/axios.ts`). Page components and hooks only use those services.
3. Money and quantities are converted at that boundary (see 2.4): the frontend works in integer fils internally, the API speaks decimal strings.

| Frontend service (`src/services/api/accounts/`) | API resource |
|---|---|
| `setup.service.ts` → `chartService` | `/accounts/chart` |
| `setup.service.ts` → `customerService`, `vendorService` | `/accounts/customers`, `/accounts/vendors` |
| `setup.service.ts` → `itemService` | `/accounts/items` |
| `setup.service.ts` → `jobService` | `/accounts/jobs` |
| `setup.service.ts` → `seriesService`, `accountsSettingsService` | `/accounts/series`, `/accounts/settings` |
| `sales.service.ts` | `/accounts/quotations`, `/invoices`, `/delivery-notes`, `/credit-notes`, `/receipts` |
| `purchases.service.ts` | `/accounts/bills`, `/purchase-returns`, `/vendor-payments` |
| `ledger.service.ts` | `/accounts/ledger/*` |
| `module.service.ts` | `/platform/companies/{id}/modules` |

Frontend status: every module is built: Dashboard, Sales, Purchases, Banking (accounts, money in/out, transfers, reconciliation), Inventory (items, item ledger, stock adjustments), Accounting (chart, journal vouchers, journal register, trial balance, account ledger, number series, settings, data import) and Reports.

---

## 2. Conventions

### 2.1 Base URL and auth
- Base: `/api/v1`
- Every request carries `Authorization: Bearer <JWT>`.
- The token identifies the user, their role and their `company_id`. **Never accept `company_id` from the request body or query for tenant scoping.** Every Accounts table is filtered by the caller's company.

### 2.2 Roles and permissions
| Permission | Meaning | Roles today |
|---|---|---|
| `accounts:view` | Read any Accounts screen | ADMIN, ACCOUNTANT |
| `accounts:manage` | Create, post and cancel documents | ADMIN, ACCOUNTANT |
| `accounts:viewMargin` | See cost, margin and average cost | ADMIN, ACCOUNTANT |
| `accounts:setup` | Chart of accounts, number series, settings, period lock | ADMIN, ACCOUNTANT |

`ACCOUNTANT` is a company user who works only in Accounts. An Admin (or Super Admin) creates them; they have no sub company. Every API outside `/accounts/*` returns `403`, except their own `/auth/*` calls and reading their company's module subscription and logo. Permissions stay data-driven (`ACCOUNTS.PERMISSIONS`), so a narrower role can be added without code changes.

Super Admin roles do not use Accounts. `SUPER_ADMIN_VIEWER` is read-only everywhere: every non-GET request returns `403 READ_ONLY_ACCOUNT`.

### 2.3 Module and feature gate
Every Accounts request checks the caller's company subscription (section 3.2):

| Path prefix | Required feature |
|---|---|
| any `/accounts/*` | module `accounts` enabled |
| `/quotations`, `/invoices`, `/delivery-notes`, `/credit-notes`, `/receipts`, `/customers` (writes) | `accounts.sales` |
| `/bills`, `/purchase-returns`, `/vendor-payments`, `/vendors` (writes) | `accounts.purchases` |
| `/bank-*`, `/contras` | `accounts.banking` |
| `/chart` (writes), `/journals`, `/series`, `/settings`, `/ledger/entries`, `/ledger/trial-balance` | `accounts.accounting` |
| `/items` ledger, `/stock-adjustments` | `accounts.inventory` |
| `/reports/*` | `accounts.reports` |

Masters (customers, vendors, items, jobs, chart) are **readable** whenever the module is on, because every document form needs them.

Failure: `403` with `code: "FEATURE_DISABLED"` and message `"<Feature> is not enabled for your organisation. Contact your administrator."` The frontend shows this message as is.

### 2.4 Money, quantities, dates
- Currency is KWD only. No currency field anywhere.
- **Amounts are JSON strings with exactly 3 decimals**: `"1234.500"`. Negative: `"-12.000"`.
- **Quantities are JSON strings with up to 3 decimals**: `"1.5"`, `"3000"`.
- Database: `NUMERIC(18,3)` for amounts and quantities. Never floats.
- Rounding: every line amount = `round_half_up(qty × rate, 3)`. Document totals are the sum of rounded line amounts.
- Average cost per unit is stored at 3 decimals; stock value = `round_half_up(qty × avg_cost, 3)`.
- Dates: `YYYY-MM-DD` (Asia/Kuwait business date). Timestamps: ISO 8601 UTC.

### 2.5 Errors
```json
{ "message": "Not enough stock of QL-CAM-4MP (Hikvision 4MP Dome Camera): 30 pcs available, 100 needed",
  "code": "INSUFFICIENT_STOCK",
  "fields": { "lines[0].qty": "..." } }
```
| HTTP | When |
|---|---|
| 400 | Validation failed (`fields` optional) |
| 401 | Missing or invalid token |
| 403 | `READ_ONLY_ACCOUNT`, `FEATURE_DISABLED`, `FORBIDDEN` |
| 404 | Not found **or belongs to another company** (never reveal other tenants' ids) |
| 409 | Business conflict: duplicate code, period locked, already posted, has payments, etc. |

`message` must be a complete sentence a user can act on; the frontend shows it in a toast. The mock's messages are the reference wording.

### 2.6 Transactions and concurrency
- Every write runs in **one database transaction**. Posting a document writes the document, its journal entry, stock movements, item cost changes, allocations and the next number atomically. Any failure rolls everything back.
- **Number series** are allocated inside that transaction with `SELECT ... FOR UPDATE` on the series row, so numbers are gapless and never duplicated.
- Stock checks lock the affected item rows (`FOR UPDATE`) to stop two invoices overselling.
- Optional: accept `Idempotency-Key` on POST endpoints that post documents.

### 2.7 Lists
List endpoints return `{ "data": [...], "total": n, "page": p, "pageSize": s }` and accept `page`, `pageSize` (default 50, max 200), `search`, `sortBy`, `sortDir`. The mock returns plain arrays; the frontend adapter will unwrap `data`.

### 2.8 Audit
Every write logs to the platform activity log: user, action (`CREATED`, `UPDATED`, `DELETED`, `CANCELLED`), module `Accounts`, target (e.g. `Invoice INV-00042`), details, company. Cancellation reasons are stored on the document and in the log.

---

## 3. Platform prerequisites

### 3.1 Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/auth/login` | `{ email, password }` → `{ token, user }`. Reject inactive users, and users whose company or sub-company is inactive (`Your company's workspace is paused. Ask your administrator to reactivate it.`). |
| GET | `/auth/me` | Current user, used on reload |
| POST | `/auth/logout` | Invalidate the token |

`user`: `{ id, email, firstName, lastName, role, companyId, companyName, subCompanyId, subCompanyName, isActive }`.

### 3.2 Company modules
| Method | Path | Who |
|---|---|---|
| GET | `/platform/companies/{companyId}/modules` | Super Admin roles (any company); company users (own company only, else 404) |
| PUT | `/platform/companies/{companyId}/modules` | `SUPER_ADMIN` only |

Body / response:
```json
{
  "time":     { "enabled": true,  "features": { "time.requests": false } },
  "accounts": { "enabled": true,  "features": {} }
}
```
- A feature is on when its module is `enabled` and the feature is not explicitly `false`. Missing feature keys mean on.
- Feature keys: `time.attendance`, `time.requests`, `time.leaves`, `time.reports`, `time.devices`, `accounts.sales`, `accounts.purchases`, `accounts.banking`, `accounts.accounting`, `accounts.inventory`, `accounts.reports`.
- New companies default to Time on, Accounts off. Qlink (`company-006` in the mock) has Time off, Accounts on.
- Log every change with a readable diff (e.g. `Requests off · Devices off`).

---

## 4. Data model

All tables have `id` (UUID or prefixed string), `company_id` (FK, indexed, part of every query), `created_at`, `created_by`. Codes and numbers are unique **per company**, case-insensitive.

| Table | Key columns |
|---|---|
| `acc_settings` | `allow_negative_stock bool default false`, `ageing_buckets int[] default {30,60,90}`, `lock_date date null`, `fiscal_year_start_month int default 1`, `print_logo text null`, `print_header varchar(500) null`, `print_footer varchar(1000) null`, `print_accent varchar(7) null` |
| `acc_number_series` | `doc_type`, `label`, `prefix`, `next_number`, `padding`; unique (`company_id`,`doc_type`); unique prefix per company |
| `acc_accounts` | `code`, `name`, `type` (ASSET, LIABILITY, EQUITY, INCOME, EXPENSE), `parent_id`, `is_group`, `system_key` (nullable, unique per company), `is_bank`, `is_cash`, `is_trading`, `bank_name`, `bank_account_number`, `iban`, `status` |
| `acc_customers`, `acc_vendors` | `code`, `name`, `contact_person`, `phone`, `email`, `address`, `registration_no`, `payment_terms_days`, `opening_balance`, `status` |
| `acc_items` | `code`, `name_en`, `name_ar`, `kind` (STOCK, SERVICE), `uom`, `purchase_price`, `selling_price`, `opening_qty`, `opening_rate`, `stock_qty`, `avg_cost`, `status` |
| `acc_jobs` | `code`, `name`, `customer_id`, `status` (OPEN, CLOSED) |
| `acc_journal_entries` | `date`, `doc_type`, `source_id`, `number`, `narration`, `reversal_of` |
| `acc_journal_lines` | `entry_id`, `account_id`, `debit`, `credit`, `customer_id`, `vendor_id`, `job_id`, `memo`, `cleared_on date null` (bank reconciliation) |
| `acc_stock_movements` | `item_id`, `date`, `doc_type`, `source_id`, `number`, `qty` (signed), `unit_cost`, `party_name` |
| `acc_quotations` + `acc_quotation_lines` | header: `number`, `customer_id`, `date`, `valid_until`, `job_id`, `reference`, `notes`, `attention`, `contact`, `doc_title`, `rfq_date`, `quote_by`, `delivery_lead_time`, `payment_terms`, `general_note`, `discount`, `total` (net), `status`, `invoice_id` |
| `acc_sales_invoices` + lines | `number` (null while draft), `customer_id`, `date`, `due_date`, `job_id`, `reference`, `notes`, `discount`, `total` (net), `paid`, `status`, `quotation_id`, `is_proforma`, `proforma_number`, `posted_at`, `cancelled_at`, `cancel_reason` |
| `acc_delivery_notes` + lines | `number`, `invoice_id`, `customer_id`, `date`, `delivery_address`, `notes` |
| `acc_credit_notes` + lines | `number`, `customer_id`, `invoice_id`, `date`, `restock`, `job_id`, `total`, `allocated`, `status` |
| `acc_receipts` | `number`, `customer_id`, `date`, `method` (CASH, BANK), `account_id`, `amount`, `reference`, `notes`, `status` |
| `acc_allocations` | `payment_type` (RECEIPT, CREDIT_NOTE, VENDOR_PAYMENT, PURCHASE_RETURN), `payment_id`, `document_type` (INVOICE, BILL), `document_id`, `amount` |
| `acc_purchase_bills`, `acc_purchase_returns`, `acc_vendor_payments` | mirror of the sales side (section 7) |
| `acc_journals` + lines, `acc_contras`, `acc_stock_adjustments` + lines | section 8 |
| `acc_bank_reconciliations` | `account_id`, `statement_date`, `statement_balance`, `status` |
| `acc_import_batches` | section 10 |

**Document lines** (`*_lines`): `item_id`, snapshot columns `item_code`, `name_en`, `name_ar`, `uom` (copied at save so later item edits never change old documents), `qty`, `rate`, `amount`, `unit_cost` (internal), `est_unit_cost` (quotations only, internal).

`paid` and `allocated` may be stored for speed but must always equal the sum of live allocations; recompute inside the posting transaction.

### 4.1 Seeded chart (per new Accounts company)
Seed the chart, number series and settings when Accounts is first enabled. The mock's seed (`seed.ts`) is the reference: codes 1000 to 5260 with these **system accounts** (cannot be deleted, type cannot change, cannot be deactivated):

| system_key | Code | Account |
|---|---|---|
| CASH | 1110 | Cash in Hand (`is_cash`) |
| RECEIVABLES | 1130 | Accounts Receivable |
| INVENTORY | 1140 | Inventory |
| PAYABLES | 2110 | Accounts Payable |
| RETAINED_EARNINGS | 3200 | Retained Earnings |
| OPENING_EQUITY | 3300 | Opening Balance Equity |
| SALES | 4100 | Sales (trading) |
| SALES_RETURNS | 4110 | Sales Returns (trading) |
| SERVICE_INCOME | 4200 | Installation & Service Income (trading, so invoiced services count as sales in revenue, gross profit and the dashboard; script 58 sets it on existing books) |
| COGS | 5100 | Cost of Goods Sold (trading) |
| PURCHASES_EXPENSE | 5110 | Direct Job Expenses (trading) |
| STOCK_ADJUSTMENT | 5120 | Stock Adjustments (trading) |

Default series: `QT-` Quotation, `INV-` Sales Invoice, `DN-` Delivery Note, `SR-` Sales Return / Credit Note, `PB-` Purchase Bill, `PR-` Purchase Return, `CR-` Cash Receipt, `CP-` Cash Payment, `BR-` Bank Receipt, `BP-` Bank Payment, `JV-` Journal, `CV-` Contra, `SA-` Stock Adjustment, `OB-` Opening. Padding 5 (`INV-00042`). Prefixes to be confirmed by Qlink (BRD 5.3).

---

## 5. The posting engine (core rules)

Implement once, reuse for every document. Mirrors `engine.ts`.

**post(entry)**
- Reject if `date <= settings.lock_date` (`409 PERIOD_LOCKED`: `The books are locked up to YYYY-MM-DD. Choose a later date.`).
- Drop zero lines. Need at least 2 lines.
- No negative amounts; a line has a debit or a credit, not both.
- Target accounts must exist, be active, and not be groups.
- **Sum of debits must equal sum of credits** exactly, else `400 UNBALANCED`. Add a DB-level check too (deferred constraint or trigger).

**reverse(source_id)**: for each original entry of a document, post an equal and opposite entry dated `max(today, original date)`, `reversal_of = original.id`, narration `Cancelled: ...`. Never delete or edit posted entries.

**Stock: weighted average cost**
- `stock_in(item, qty, unit_cost)`: `new_avg = (stock_qty × avg_cost + qty × unit_cost) / (stock_qty + qty)`, rounded to 3 decimals; `stock_qty += qty`; write a movement.
- `stock_out(item, qty)`: if `!allow_negative_stock && stock_qty < qty` → `409 INSUFFICIENT_STOCK`. Cost leaves at the current `avg_cost`; returns that cost per unit; `stock_qty -= qty`; write a movement.
- `stock_out_at_cost(item, qty, unit_cost)` (reversing a goods receipt): removes that value and re-averages the remainder.
- SERVICE items never move stock.

**Payment status** (invoices and bills, computed on read):
`PAID` if `paid >= total`; else `OVERDUE` if `due_date < today`; else `PARTIAL` if `paid > 0`; else `UNPAID`. Drafts report `DRAFT`, cancelled `CANCELLED`.

---

## 6. Sales endpoints (frontend built)

All under `/api/v1/accounts`.

### 6.1 Customers
| Method | Path | Notes |
|---|---|---|
| GET | `/customers?search=&status=` | Each row `{ party: Customer, balance }`. `balance` = Receivables debit minus credit for this customer (what they owe). |
| GET | `/customers/{id}` | `{ party, balance }` |
| POST | `/customers` | Body below |
| PUT | `/customers/{id}` | Same body; `status` allowed |

```json
{ "code": "C-0005", "name": "Al Mulla Real Estate", "contactPerson": "...", "phone": "+965 ...",
  "email": "...", "address": "...", "registrationNo": "CR-331045", "paymentTermsDays": 30,
  "openingBalance": "1250.000", "status": "ACTIVE" }
```
- `code` unique (`409 DUPLICATE_CODE`: `Customer code "C-0005" is already in use`).
- **Opening balance** posts an `OPENING` entry dated at the cut-over (the date of the company's opening entry): Dr Receivables (customer) / Cr Opening Balance Equity. Changing it later posts only the difference.

Vendors: identical at `/vendors` with Payables, credit-normal (balance = what we owe), opening Cr Payables (vendor) / Dr Opening Balance Equity.

### 6.2 Items
| Method | Path | Notes |
|---|---|---|
| GET | `/items?search=&kind=&status=` | Search matches code, English name and Arabic name |
| POST | `/items` | Body below |
| PUT | `/items/{id}` | Opening stock not editable; `kind` cannot change once the item has movements |
| GET | `/items/{id}/ledger` | Section 9.3 |

```json
{ "code": "QL-CAM-4MP", "nameEn": "Hikvision 4MP Dome Camera", "nameAr": "كاميرا قبة هيكفيجن 4 ميجابكسل",
  "kind": "STOCK", "uom": "pcs", "purchasePrice": "18.500", "sellingPrice": "27.000",
  "openingQty": "40", "openingRate": "18.500", "status": "ACTIVE" }
```
- `nameAr` required and must contain Arabic script; store as UTF-8.
- Opening stock (create only): stock_in at `openingRate`, post Dr Inventory / Cr Opening Balance Equity at the cut-over date.
- Response includes `stockQty`, `avgCost` (omit `avgCost` and `purchasePrice` for users without `accounts:viewMargin`).

### 6.3 Jobs
`GET /jobs`, `POST /jobs`, `PUT /jobs/{id}` with `{ code, name, customerId?, status: OPEN|CLOSED }`. Closed jobs cannot be put on new documents (`409 JOB_CLOSED`).

### 6.4 Quotations (BR-SAL-02)
| Method | Path | Notes |
|---|---|---|
| GET | `/quotations?customerId=&status=&search=` | |
| GET | `/quotations/{id}` | |
| POST | `/quotations` | Numbered immediately (QUOTATION series). No ledger posting. |
| PUT | `/quotations/{id}` | Not when `CONVERTED` |
| POST | `/quotations/{id}/status` | `{ "status": "SENT" | "ACCEPTED" | "REJECTED" | "DRAFT" }` |
| POST | `/quotations/{id}/convert?proforma=true\|false` | Creates a **draft** invoice, or with `proforma=true` a proforma invoice (PI- number, nothing posted); returns it 

Body (shared by quotations and invoices, `SalesDocInput`):
```json
{ "customerId": "...", "date": "2026-12-11", "dueDate": "2027-01-10", "jobId": null,
  "reference": "PO-7781", "notes": "...", "discount": "0.500",
  "lines": [ { "itemId": "...", "qty": "10", "rate": "27.000" } ] }
```
For quotations `dueDate` is the valid-until date and `reference` is the customer's RFQ number.

**Discount.** `discount` (default `0`, never negative, never more than the lines total, else 400) is the "Discount / RoundOff" of the commercial layout. `total` is always the **net** after it, so balances, receipts, ageing and margin need no change. A posted invoice adds one line to its entry: Dr Sales Discounts (`4120`, system key `SALES_DISCOUNT`, trading) for the discount, so Receivables gets the net and income keeps the full line amounts. Books created before this account existed get it on the first Accounts request after the upgrade (if code `4120` is already taken, posting a discounted invoice answers 400 naming the missing account).

**Commercial quotation fields** (quotations only, all optional text unless noted): `attention` (Attn), `contact` (Tel / Email), `docTitle`, `rfqDate` (date), `quoteBy`, `deliveryLeadTime`, `paymentTerms`, `generalNote` (standard scope / exclusions note; the form pre-fills a default). The quotation print (`/print/accounts/quotation/{id}`) is the client's "Commercial Quotation" sheet: these fields, the lines as Sl. No. / Description / Quantity / Unit / Unit Price / Ext. Price, Total Amount, Discount / RoundOff, Net Amount in figures and in words, Validity (days and date from `validUntil`), and `notes` as General Notes. Each line stores `estUnitCost` = item `avg_cost` (stock) or `purchase_price` (service) at save time, for job costing.

Convert: copies customer, job, notes, discount and lines (re-snapshotting names), `reference` = quotation reference or its number, `date` = today, `due_date` = today + customer terms. Quotation → `CONVERTED`, `invoice_id` set. Rejected or already converted → 409.

### 6.5 Sales invoices (BR-SAL-03, 04, 05)
| Method | Path | Notes |
|---|---|---|
| GET | `/invoices?customerId=&jobId=&status=&search=&from=&to=` | `status` matches either doc status or payment status |
| GET | `/invoices/{id}` | Includes computed fields below |
| POST | `/invoices?post=true|false` | Create draft, or create and post |
| PUT | `/invoices/{id}?post=true|false` | **Drafts only** |
| POST | `/invoices/{id}/post` | Draft → posted |
| DELETE | `/invoices/{id}` | Drafts only; a linked quotation goes back to `ACCEPTED` |
| POST | `/invoices/{id}/cancel` | `{ "reason": "..." }` (min 3 chars) |
| GET | `/customers/{id}/open-invoices` | Posted, unpaid, oldest first: `{ id, number, date, dueDate, total, paid, balance, daysOverdue }` |

Read model adds: `paymentStatus`, `balance` (= total − paid, posted only), and for `accounts:viewMargin` users only: `cost`, `margin` and per-line `unitCost`.

**Proforma invoices.** The create body takes `"proforma": true` (ignored on update: the type is fixed once saved). A proforma takes its number from the PROFORMA_INVOICE series (`PI-`) at once, prints as "Proforma Invoice" and posts nothing: no receivable, income, stock movement or customer credit. It stays `status: DRAFT` with `proforma: true`, `proformaNumber` and `paymentStatus: PROFORMA` (also a list filter; `status=DRAFT` lists plain drafts only). It can be edited or deleted like a draft. `POST /invoices/{id}/post` (or `PUT ...?post=true`) converts it: it posts as below with an `INV-` number, `proforma` becomes false and `proformaNumber` is kept for reference. `POST /invoices?post=true` with `"proforma": true` is refused (400).

Validation: customer active; job open; `dueDate >= date`; at least one line; qty > 0; rate ≥ 0; total > 0 to post.

**Posting (sales invoice)**, number from SALES_INVOICE series:
```
Dr  Receivables (customer, job)           total
Cr  Sales            (stock lines)        line amount   (job)
Cr  Service income   (service lines)      line amount   (job)
Dr  Cost of goods sold (job)              Σ qty × avg_cost of stock lines
Cr  Inventory                             same
```
Stock: `stock_out` per stock line; save the returned cost as the line's `unit_cost`.

**Cancel**: only POSTED; refuse if `paid > 0` (`409 HAS_PAYMENTS`: `This invoice has payments or credit notes against it. Cancel those first.`) or if a posted credit note links to it. Reverse entries; stock_in each stock line at its `unit_cost`; status `CANCELLED`; the number is kept.

**Profit margin must never appear on customer documents.** The print/PDF endpoints build their payload from a separate DTO with no cost fields (section 11).

### 6.6 Delivery notes (BR-SAL-06)
| Method | Path | Notes |
|---|---|---|
| GET | `/delivery-notes?invoiceId=&customerId=` | |
| GET | `/delivery-notes/{id}` | |
| GET | `/invoices/{id}/delivery-remaining` | Stock lines grouped per item: `{ itemId, itemCode, nameEn, nameAr, uom, invoiced, delivered }` |
| POST | `/delivery-notes` | `{ invoiceId, date, deliveryAddress?, notes?, lines: [{ itemId, qty }] }` |

- Only from POSTED invoices. Per item, `qty <= invoiced − already delivered` (`409 OVER_DELIVERY`).
- **No ledger posting and no stock movement**: stock left on the invoice (decision D5).
- Lines carry code, both names, unit and quantity only. No prices anywhere in the response.

### 6.7 Credit notes / sales returns (BR-SAL-07)
| Method | Path | Notes |
|---|---|---|
| GET | `/credit-notes?customerId=&invoiceId=` | |
| GET | `/credit-notes/{id}` | |
| POST | `/credit-notes` | Posts immediately (SALES_RETURN series) |
| POST | `/credit-notes/{id}/cancel` | `{ reason }` |

```json
{ "customerId": "...", "date": "...", "invoiceId": "optional", "restock": true,
  "jobId": null, "reference": "...", "notes": "...", "lines": [ { "itemId": "...", "qty": "2", "rate": "27.000" } ] }
```
- With `invoiceId`: same customer, invoice POSTED, every item must be on it, and `qty + earlier returns <= invoiced qty` (`409 OVER_RETURN`). Job defaults to the invoice's.
- **Posting**:
```
Dr  Sales returns (job)                   total
Cr  Receivables (customer, job)           total
-- if restock, for stock lines:
Dr  Inventory                             Σ qty × unit_cost
Cr  Cost of goods sold (job)              same
```
`unit_cost` = the linked invoice line's `unit_cost` for that item, else the current `avg_cost`; stock_in at that cost.
- **Allocation**: if linked, allocate `min(total, invoice balance)` to the invoice (`acc_allocations`, payment_type CREDIT_NOTE). The remainder is customer credit on account.
- Cancel: reverse entries; if restocked, `stock_out_at_cost` per line; remove allocations.

### 6.8 Customer receipts (BR-SAL-08, BR-ACC-05)
| Method | Path | Notes |
|---|---|---|
| GET | `/receipts?customerId=&from=&to=` | |
| GET | `/receipts/{id}` | |
| POST | `/receipts` | Posts immediately |
| POST | `/receipts/{id}/cancel` | `{ reason }` (e.g. bounced cheque) |

```json
{ "customerId": "...", "date": "...", "method": "BANK", "accountId": "<bank ledger account>",
  "amount": "185.000", "reference": "CHQ 004512", "notes": "",
  "allocations": [ { "documentId": "<invoice id>", "amount": "185.000" } ] }
```
- `method: CASH` → `accountId` must be an `is_cash` account, series CASH_RECEIPT. `BANK` → `is_bank`, series BANK_RECEIPT.
- `Σ allocations <= amount`; each allocation ≤ that invoice's balance; invoices must be the customer's and POSTED.
- **Posting**: Dr Cash/Bank `amount` / Cr Receivables (customer) `amount`. Unallocated money stays on account.
- Response: `{ id, number, ..., allocations: [{ documentId, documentNumber, amount }], status }`.
- Cancel: refuse if the bank line is reconciled (`409 RECONCILED`); reverse; remove allocations.

---

## 7. Purchases (frontend built)

Mirror of Sales with vendors and payables.

| Resource | Endpoints | Series |
|---|---|---|
| Vendors | as customers, `/vendors` | |
| Purchase orders | `GET/POST /purchase-orders`, `GET/PUT /purchase-orders/{id}`, `POST /purchase-orders/{id}/status` (`DRAFT` or `SENT`), `POST /purchase-orders/{id}/cancel` `{ reason }`, `POST /purchase-orders/{id}/convert` (returns a draft bill) | PURCHASE_ORDER (`PO-`) |
| Purchase bills | `GET/POST /bills`, `GET/PUT /bills/{id}` (draft), `POST /bills/{id}/post`, `DELETE` draft, `POST /bills/{id}/cancel`, `GET /vendors/{id}/open-bills` | PURCHASE_BILL |
| Purchase returns / vendor credits | `GET/POST /purchase-returns`, `POST /purchase-returns/{id}/cancel` | PURCHASE_RETURN |
| Vendor payments | `GET/POST /vendor-payments`, `POST /vendor-payments/{id}/cancel` | CASH_PAYMENT or BANK_PAYMENT |

Bill body: `{ vendorId, vendorRef, date, dueDate, jobId?, reference?, notes?, lines: [{ itemId, qty, rate }] }`. Also allow **expense lines** without an item: `{ accountId, description, amount }` for non-stock costs and direct job expenses.

**Purchase orders**: `{ vendorId, date, expectedDate, jobId?, reference?, deliveryAddress?, notes?, lines: [{ itemId, qty, rate }] }`. Numbered when saved, never posted, no stock movement. Statuses `DRAFT`, `SENT`, `CONVERTED`, `CANCELLED`; converted or cancelled orders cannot be edited (`409`). **Convert** creates a draft bill with the order's vendor, job, notes and lines, dated today, due on the vendor's payment terms, `reference` = the order number; the order becomes `CONVERTED` with `billId` set. Deleting that draft bill sets the order back to `SENT`. Companies created before purchase orders existed get the `PO-` series automatically on their next request.

**Bill posting**
```
Dr  Inventory            stock lines      (stock_in at rate → updates avg cost)
Dr  Direct job expenses  service lines    (job)
Dr  <expense account>    expense lines    (job)
Cr  Payables (vendor, job)                total
```
Bill rules (as built in `purchases.service.ts`):
- A bill needs at least one item line or expense line. Lines may be all expense lines.
- Stock lines are received at the bill rate: `unit_cost = rate`, `stock_in` re-averages the item's cost. Service item lines go to Direct Job Expenses (`PURCHASES_EXPENSE`).
- Expense lines `{ accountId, description, amount }` may post only to an active, non-group `EXPENSE` or `ASSET` account that is not a bank or cash account and not Receivables, Payables, Inventory, Opening Balance Equity or Retained Earnings. Message: `Expense line <n>: "<account>" cannot take a bill expense`. Store snapshots of the account code and name on the line.
- `vendorRef` is the vendor's own invoice number. Posting a second bill with the same `vendorRef` for the same vendor (case-insensitive, posted bills only) is `409`: `Vendor invoice <ref> from <vendor> is already entered as PB-00012`.
- Drafts have no number; the `PURCHASE_BILL` number is taken when the bill posts. Only drafts can be edited or deleted.
- `GET /bills` returns each bill with `paymentStatus` and `balance` (same rules as invoices).

**Purchase return** (always posted on save; number from `PURCHASE_RETURN`):
```
Dr  Payables (vendor)          total (what the vendor credits)
Cr  Inventory                  stock lines at the cost they came in at
Cr  Direct job expenses        service lines
Cr/Dr Stock adjustments        stock lines: return amount minus that cost (when the return rate differs)
```
- Linked to a bill: the bill must be posted and belong to the vendor; each item must be on the bill and the quantity cannot exceed billed minus earlier returns (`<code>: only <n> <uom> can still be returned on PB-...`). Stock leaves at the bill line's cost (`stock_out_at_cost`).
- Not linked: stock leaves at the current average cost (`stock_out`).
- `allocated = min(total, bill balance)` is taken off the linked bill; the remainder is credit with the vendor.
- Cancel: reverse, put the stock back at the cost it left at, give back the allocation.

**Vendor payment** (number from `CASH_PAYMENT` or `BANK_PAYMENT` by method):
```
Dr  Payables (vendor)          amount
Cr  Cash or Bank               amount
```
- The account must be a cash account for `CASH` and a bank account for `BANK`.
- Allocations to the vendor's posted bills cannot exceed each bill's balance or, in total, the amount. Unallocated money is an advance to the vendor.
- Cancel: refuse if the bank line is reconciled; reverse; bills become unpaid again.

**Cancel bill**: refuse if anything is paid or returned against it, or if a posted return is linked; take each stock line back out at its bill cost (`stock_out_at_cost`, refused when the stock has already been sold and negative stock is off: `Not enough stock of <code> to reverse this document`); reverse the postings.

---

## 8. Banking, vouchers, stock adjustments, credits (frontend built)

Mock: `banking.service.ts`, `adjustments.service.ts`, `credits.service.ts`.

### 8.1 Bank and cash accounts (BR-BNK-01)
| Method | Path | Notes |
|---|---|---|
| GET | `/bank-accounts` | Every cash and bank ledger account: `[{ account, balance, uncleared, lastReconciledOn? }]` (`uncleared` for banks only) |
| POST | `/bank-accounts` | `{ code, name, bankName, accountNumber, iban?, openingBalance }`. Creates an `is_bank` ledger account under the bank group; a non-zero opening balance posts against Opening Balance Equity at the cut-over date |

### 8.2 Vouchers
One resource for the three non-document entries. `GET /vouchers?kind=&accountId=&from=&to=&search=`, `GET /vouchers/{id}`, `POST /vouchers/{id}/cancel` `{ reason }` (refused while any line is reconciled).

Voucher: `{ id, number, kind, date, narration, reference?, lines: JournalLine[], total, accountId?, counterAccountId?, jobId?, status, createdAt, createdBy, cancelledAt?, cancelReason? }`, `kind` one of `JOURNAL`, `CONTRA`, `MONEY_IN`, `MONEY_OUT`.

**Money in / out (BR-BNK-03)**: `POST /vouchers/money` `{ kind: MONEY_IN|MONEY_OUT, date, accountId, counterAccountId, amount, narration, reference?, jobId? }`. Feature `accounts.banking`.
- `accountId` must be a cash or bank account; numbered CASH_RECEIPT / BANK_RECEIPT for money in, CASH_PAYMENT / BANK_PAYMENT for money out (same series as customer receipts and vendor payments).
- `counterAccountId` must not be cash or bank (`For a move between cash and bank accounts, use a transfer`) and not Receivables, Payables or Inventory (those move only through their documents).
- Money in: Dr cash/bank, Cr counter. Money out: Dr counter (with `jobId`), Cr cash/bank. Narration at least 3 characters.

**Contra / transfer**: `POST /vouchers/contra` `{ date, fromAccountId, toAccountId, amount, reference?, narration? }`. Both cash or bank, different. Dr to / Cr from. Series CONTRA. Feature `accounts.banking`.

**Journal voucher (BR-ACC-03)**: `POST /vouchers/journal` `{ date, narration, reference?, lines: [{ accountId, debit, credit, jobId?, memo? }] }`. Feature `accounts.accounting`. At least two non-zero lines, must balance, accounts active and not groups. **Receivables, Payables and Inventory are refused** (decision D12: party and stock balances change only through documents, so statements and stock always agree with the ledger). Series JOURNAL.

### 8.3 Bank reconciliation (BR-BNK-02)
| Method | Path | Notes |
|---|---|---|
| GET | `/bank-accounts/{id}/reconciliation?statementDate=` | `{ account, statementDate, bookBalance, clearedBalance, lines }` |
| PUT | `/bank-accounts/{id}/reconciliation/lines` | `{ entryIds: [], clearedOn: "YYYY-MM-DD" \| null }` ticks or unticks lines |

- One line per journal entry touching the account: `{ entryId, date, number, docType, sourceId, narration, debit, credit, clearedOn? }`, stored as `cleared_on` per entry and account.
- `lines` = uncleared lines dated on or before the statement date, plus lines cleared on that statement date (so they can be unticked).
- A cancelled document and its reversal are hidden from the list unless one side is already ticked.
- Opening balance entries count as cleared on their date and cannot be ticked.
- `clearedBalance` = sum of lines cleared on or before the statement date. The screen compares it with the statement closing balance the user types; difference 0 = reconciled.
- A line cleared before its own date is refused. Documents with a cleared bank line cannot be cancelled (`... reconciled with a bank statement. Un-reconcile it first.`).

### 8.4 Stock adjustments (BR-INV-02)
`GET /stock-adjustments?itemId=`, `GET /stock-adjustments/{id}`, `POST /stock-adjustments`, `POST /stock-adjustments/{id}/cancel`. Feature `accounts.inventory`.
- Body `{ date, reason, notes?, lines: [{ itemId, qty, unitCost? }] }`: `qty` is the signed change (the screen asks for the counted quantity and sends counted minus system). Stock items only, each item once, reason at least 3 characters.
- Additions: `stock_in` at `unitCost` (default the current average cost, else the purchase price). Removals: `stock_out` at the average cost (refused when negative stock is off).
- One entry for the net value: net up Dr Inventory / Cr Stock Adjustments; net down the opposite. Series STOCK_ADJUSTMENT.
- Cancel: additions leave at their cost (`stock_out_at_cost`), removals come back at theirs, entries reversed.

### 8.4a Material issues to jobs

Accessories and consumables (clamps, screws, cable ties) are usually part of a quoted lump sum and never appear on the invoice. A material issue sends them from the store to a job so the job costing report carries their cost.

| Method | Path | Notes |
|---|---|---|
| GET | `/material-issues?jobId=` | |
| GET | `/material-issues/{id}` | |
| POST | `/material-issues` | `{ "date", "jobId", "issuedTo"?, "notes"?, "costAccountId"?, "lines": [ ... ] }`. Each line is a stock item `{ "itemId", "qty" }` or a custom item `{ "description", "uom"?, "qty", "unitCost"? , "value"? }`. Numbered from the `MI-` series. Posted at once. |
| POST | `/material-issues/{id}/cancel` | `{ "reason" }`. Stock lines come back at the cost they left at; the whole entry is reversed. |

Rules: the job must exist and be open (409 `JOB_CLOSED`); quantity above zero on every line; the date must be in an open period.
- Stock lines: stock items only, each once, not more than is in stock unless negative stock is allowed. They leave at the average cost.
- Custom lines: an item not held in stock, typed on the issue. `description` is required; `uom` defaults to `pcs`; give `unitCost` (value = qty x unit cost) or `value`, the cost to the job (unit cost = value / qty). When both are sent, `value` wins.

Posting: Dr Direct Job Expenses (`5110`, tagged to the job), one line per item with memo `CODE Name x qty` (custom: `Name x qty`) / Cr Inventory for the stock lines at average cost, and Cr `costAccountId` for the custom lines. `costAccountId` defaults to Direct Job Expenses itself, so a cost already booked there untagged (for example on a bill) moves onto the job without being counted twice; choose Cash or another account when the item was paid for some other way. Each line stores `unit_cost` and `value`; custom lines have no `item_id` and come back with `custom: true`. Tables `ACC_MATERIAL_ISSUE` (`COST_ACCOUNT_ID`), `ACC_MATERIAL_ISSUE_LINE` (scripts 54, 55, 57).

### 8.5 Applying credits
Money already on a party's account (no posting needed) can settle an open document later.
| Method | Path | Notes |
|---|---|---|
| GET | `/customers/{id}/credits` | Receipts with unallocated money and credit notes with unused credit: `[{ source: RECEIPT\|CREDIT_NOTE, id, number, date, available }]` |
| GET | `/vendors/{id}/credits` | Same with `PAYMENT` and `PURCHASE_RETURN` |
| POST | `/credits/apply` | `{ source, sourceId, documentId, amount }` |

- The credit must belong to the same party as the invoice or bill; `amount` cannot exceed the credit's available amount or the document's balance.
- Receipts and payments gain an allocation line (merged per document). Credit notes and purchase returns record `applications[]` and increase `allocated`.
- Cancelling a credit note or purchase return gives back the linked document's share and every application.
- **Applied on posting.** When an invoice or bill is posted, the party's unused credit is applied to it straight away, oldest first, up to its total, in the posting's transaction. So a bill posted after a purchase return shows Paid or Partial, matching the payables balance. `POST /credits/apply` remains for credit that arrives after the document was posted.

## 9. Ledger and setup endpoints (frontend built)

### 9.1 Chart of accounts (BR-ACC-01, 02)
| Method | Path | Notes |
|---|---|---|
| GET | `/chart` | Flat list; the frontend builds the tree |
| GET | `/chart/balances?asOf=` | `{ "<accountId>": "<debit minus credit>" }` |
| POST | `/chart` | `{ code, name, type, parentId?, isGroup, isBank?, bankDetails?: { bankName, accountNumber, iban } }` |
| PUT | `/chart/{id}` | Same plus `status` |
| DELETE | `/chart/{id}` | |

Rules: code unique; the parent must be a group of the same type; no cycles; system accounts keep their type, cannot be deactivated or deleted; an account with postings or sub-accounts cannot switch between group and ledger, and cannot be deleted (deactivate instead).

### 9.2 Journal register and trial balance
- `GET /ledger/entries?from=&to=&docType=&search=` → entries with lines, newest first.
- `GET /ledger/trial-balance?from=&to=` → `{ rows: [{ account, debit, credit }], totalDebit, totalCredit }`.
  - Balance sheet accounts: cumulative to `to`.
  - Income and expense: only `from` to `to`; earlier P&L is folded into Retained Earnings so totals still balance.
  - Rows with zero balance omitted; groups omitted.
- `GET /ledger/account?accountId=|customerId=|vendorId=&from=&to=` → `{ opening, rows: [{ date, number, docType, sourceId, narration, debit, credit, balance }], closing }`. With `customerId` it is the customer statement (Receivables lines for that customer).

### 9.3 Item ledger (BR-INV-03)
`GET /items/{id}/ledger` → movements sorted by date then creation, each `{ date, docType, sourceId, number, qty, unitCost, balanceQty, partyName }`, where `balanceQty` is the running balance in that order.

### 9.4 Number series and settings
- `GET /series`; `PUT /series/{docType}` `{ prefix, nextNumber, padding }`. Prefix unique across series; `nextNumber` cannot go below the current value with the same prefix; padding 1 to 10.
- `GET /settings`; `PATCH /settings` `{ allowNegativeStock?, ageingBuckets?, lockDate?, fiscalYearStartMonth? }`. Buckets must be increasing positive integers.
- Print branding (all optional, `null` clears): `printLogo` is an image data URL (`data:image/png|jpeg|svg+xml|webp;base64,...`, up to 400,000 characters, about a 300 KB image); `printHeader` (up to 500) is printed under the company name; `printFooter` (up to 1000) at the foot of every document; `printAccent` is the template colour as `#RRGGBB` (default navy `#1e3a5f`). Every printed document (quotation, invoice, credit note, delivery note, receipt, purchase order, bill, purchase return, payment voucher, material issue note) uses one template branded from these fields. DDL `56_alter_acc_settings_add_print_branding.sql`.

---

## 10. Reports (BR-REP, frontend built)

Mock: `reports.service.ts`. Every report: `GET /reports/{name}?...&format=json|pdf|xlsx`. JSON for the screen; `pdf` and `xlsx` stream a file (`Content-Disposition: attachment`). **Same query, same numbers.** English labels, KWD to 3 decimals; Arabic item names where items are listed. The screens already export CSV and print client-side until the backend formats exist. Feature `accounts.reports`.

| name | Params | Content (as built) |
|---|---|---|
| `trial-balance` | from, to | 9.2 |
| `profit-and-loss` | from, to | Sections `revenue` (income accounts with `is_trading`), `costOfSales` (expense accounts with `is_trading`), `grossProfit`, `otherIncome`, `expenses`, `netProfit`. Each section `{ label, rows: [{ account, group, amount }], total }`, amounts in natural sign |
| `balance-sheet` | asOf | `assets`, `liabilities`, `equity` sections (rows grouped by parent group), `profitToDate` (all income minus expenses not yet closed to retained earnings), `totalLiabilitiesAndEquity`; assets must equal it |
| `ageing` | side=customers\|vendors, asOf | Per party: `current` (not yet due), one amount per bucket from `ageing_buckets` by days past due, `unapplied` (balance not tied to an open document: opening balances, unapplied receipts or credits), `total`, `lastPaymentDate`; `bucketLabels` and totals. Doubles as the debtors / creditors list |
| `analysis` | side=sales\|purchases, by=party\|item, from, to | Posted invoices minus credit notes (or bills minus returns) in the period, imported opening documents excluded: `{ label, sub, count, qty?, amount, cost?, margin? }`. Cost and margin for sales only, and only for `accounts:viewMargin` |
| `stock` | from, to | Per stock item: opening qty, received, issued, closing, average cost, value (closing at current average cost) |
| `job-costing` | (none) | Per job: quoted (quotations not rejected), revenue (income lines tagged to the job, net of discounts and returns), materials (COGS tagged: average cost of the goods invoiced), issued (expense lines from material issues: accessories taken from the store), other costs (every other expense line tagged: bill expense lines, journals, money out), profit = revenue - materials - issued - other costs |
| `job-costing/{jobId}` | (none) | JSON only. `{ job: <the summary row>, lines: [ { date, number, docType, sourceId, accountCode, accountName, memo, category, amount } ] }`, where `category` is `REVENUE`, `MATERIALS`, `ISSUED` or `OTHER`. The lines of each category add up to the summary figure. 404 for another company's job. |
| `day-book` | from, to | All entries (the Journal Register screen) |

**Dashboard**: `GET /accounts/dashboard` (module `accounts`) → `{ cashAndBank, receivables, receivablesOverdue, payables, payablesDueSoon (7 days), stockValue, monthSales, monthPurchases, monthGrossProfit, monthNetProfit, trend: [{ month, sales, purchases, profit }] (6 months, KWD numbers), overdueInvoices[5], billsDueSoon[5], topDebtors[5] }`.

**Job costing rule (decision D6)**: stock bought on a bill counts only when sold (through COGS), to avoid counting it twice. Estimated cost and variance (quoted vs actual) are a planned addition: `est_unit_cost` is already stored on quotation lines.

## 11. Printing (BR-REP-07)

`GET /print/{docType}/{id}?format=pdf` for `quotation`, `invoice`, `delivery-note`, `credit-note`, `receipt`, `vendor-payment`, `bill`, `journal`, `contra`, `stock-adjustment`.

- Render HTML templates with headless Chromium (Playwright or Puppeteer) to A4 PDF. Embed an Arabic font (Noto Naskh Arabic) and the company logo. wkhtmltopdf does not shape Arabic correctly; do not use it.
- Only the Arabic item name cell is `dir="rtl"`; everything else is English, left to right (BRD 4).
- Customer documents are built from a **print DTO without cost fields** (no `unitCost`, `estUnitCost`, `cost`, `margin`). Delivery notes have no prices or totals at all.
- Cancelled documents print with a CANCELLED watermark.
- Templates are finalised when Qlink sends their formats (BRD 5.1). The frontend's browser layout (`src/features/accounts/print/PrintDocumentPage.tsx`) shows the required fields and can be the starting HTML.

---

## 12. Legacy migration (BR-MIG, frontend built)

Mock: `migration.service.ts`. Screen: Accounting → Data Import (CSV upload or paste, templates, row-by-row check, then import). Feature `accounts.accounting`, permission `accounts:setup`.

| Method | Path | Notes |
|---|---|---|
| POST | `/import/{kind}/check` | `{ rows: [...] }` → `{ rows: [{ index, errors: [], note? }], valid, invalid, summary }`. Nothing is written |
| POST | `/import/{kind}` | Re-checks; any invalid row refuses the whole import (`<n> row(s) have problems. Fix them and check again.`); otherwise applies all rows in one transaction |

Kinds, in the recommended order, with the CSV columns the screen maps:
1. `customers`, `vendors`: `code, name, contact_person, phone, email, payment_terms_days`. Codes unique (in the file and in the books). Created with opening balance 0.
2. `items`: `code, name_en, name_ar, type (STOCK|SERVICE), uom, purchase_price, selling_price, opening_qty, opening_rate`. Arabic name required in Arabic script. Opening stock posts Dr Inventory / Cr Opening Balance Equity at the cut-over date.
3. `open-invoices`: `customer_code, invoice_number, date, due_date, amount, reference`. Each becomes a POSTED invoice with its original number, no lines, `opening: true`, posted Dr Receivables / Cr Opening Balance Equity on its own date. It appears in open invoices, ageing and statements, and receipts can be matched to it.
4. `open-bills`: `vendor_code, vendor_invoice_number, date, due_date, amount, reference`. POSTED bill numbered `OB-<vendor invoice number>`, `vendorRef` = that number, Dr Opening Balance Equity / Cr Payables.
5. `account-balances`: `account_code, debit, credit`. Balance sheet accounts only, never Receivables, Payables, Inventory or Opening Balance Equity, never groups; a debit or a credit per row. One OPENING entry; any difference goes to Opening Balance Equity.

**Opening balance replacement**: when open invoices (or bills) are imported for a party that has a single opening balance, that opening balance is reversed and set to 0 in the same transaction, so the imported documents carry the balance instead (the check returns a `note` saying so). This is what lets receipts and payments be matched to old balances.

Rules: dates `YYYY-MM-DD`, not in the future, due date on or after the date, amounts above zero, numbers unique. All opening data posts against Opening Balance Equity. Before go-live, Qlink signs off that the migrated Trial Balance and stock totals equal the old system's (BR-MIG-02). Start live series after the highest imported number if the formats could collide.

## 13. Decisions assumed (change before build if needed)

| # | Decision | Assumed |
|---|---|---|
| D1 | Books kept per | Company (the legal entity). Sub-companies are not used in Accounts. |
| D2 | Editing posted documents | Not allowed. Cancel (reversal entry, number kept) and recreate. Drafts are freely editable. |
| D3 | Period lock | Yes, `lock_date` in settings. |
| D4 | Negative stock | Blocked by default; a setting allows it. |
| D5 | When stock leaves | On the sales invoice. Delivery notes do not move stock. |
| D6 | Job costing | Section 10 rule. |
| D7 | Margin visibility | `accounts:viewMargin` (Admin today). |
| D8 | Number series | Contra series added; numbers do not restart per financial year. |
| D9 | Tax | None (no VAT in Kuwait). No tax fields. |
| D10 | Financial year | Starts January (setting). |
| D11 | Credit/receipt left over | Stays on the party's account until the party's next invoice or bill is posted, which uses it automatically; `POST /credits/apply` (8.5) allocates it to documents that are already open. |
| D12 | Journals on control accounts | Journal vouchers cannot post to Receivables, Payables or Inventory; use credit notes, purchase returns, receipts, payments and stock adjustments so party statements and stock always agree with the ledger. |

---

## 14. Acceptance checks for the backend

The mock passes these; the API must too (they can become integration tests):

1. Fresh company: trial balance balances after opening balances.
2. Quotation 10 × 27.000 + 1 service 50.000 = 320.000; convert gives an unnumbered draft; posting numbers it `INV-00001`.
3. Posting an invoice lowers stock and records cost at average cost; margin = total − cost.
4. Selling more than in stock fails and leaves stock, numbers and entries unchanged.
5. A 200.000 receipt against a 320.000 invoice makes it Partially paid; allocating more than the balance fails.
6. Delivering more than invoiced fails.
7. A restocking credit note for 2 units raises stock by 2 at the invoice's cost and reduces the invoice balance.
8. An invoice with payments cannot be cancelled; after cancelling the receipt and the credit note it can, and stock, customer balance and trial balance all return to their starting values.
9. A company without the Accounts module gets `403 FEATURE_DISABLED` on every endpoint.
10. Another company's ids return 404.
