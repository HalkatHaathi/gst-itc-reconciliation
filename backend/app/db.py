import os

import psycopg
from psycopg.rows import dict_row

DATABASE_URL = os.environ["DATABASE_URL"]

# Demo seed only: used when SEED_DEMO=1 (tests, local demos). Real users are created with `python -m app.admin`.
DEV_PASSWORD = os.environ.get("DEMO_PASSWORD")

SCHEMA = """
create table if not exists tenant (id serial primary key, name text not null unique);

create table if not exists app_user (
    id serial primary key,
    tenant_id int not null references tenant(id),
    email text not null unique,
    role text not null check (role in ('owner', 'executive', 'approver', 'ca')),
    password_hash text not null
);

-- Ticket 1 created month with a text tenant and only seed data; replace it once.
do $$ begin
    if exists (select 1 from information_schema.columns where table_name = 'month' and column_name = 'tenant') then
        drop table month;
    end if;
end $$;

create table if not exists month (
    id serial primary key,
    tenant_id int not null references tenant(id),
    period text not null,
    status text not null check (status in ('open', 'in_review', 'approved')),
    invoice_count int not null,
    unique (tenant_id, period)
);

alter table tenant add column if not exists gstin text;

create table if not exists book_record (
    id serial primary key,
    tenant_id int not null references tenant(id),
    period text not null,
    row_no int not null,
    supplier_name text not null,
    supplier_gstin text not null,
    invoice_no text not null,
    invoice_date date not null,
    taxable numeric(14,2) not null,
    igst numeric(14,2) not null,
    cgst numeric(14,2) not null,
    sgst numeric(14,2) not null,
    total numeric(14,2) not null,
    ledger text not null,
    unique (tenant_id, period, row_no)
);

create table if not exists portal_record (
    id serial primary key,
    tenant_id int not null references tenant(id),
    period text not null,
    supplier_gstin text not null,
    supplier_name text not null,
    invoice_no text not null,
    invoice_date date not null,
    taxable numeric(14,2) not null,
    igst numeric(14,2) not null,
    cgst numeric(14,2) not null,
    sgst numeric(14,2) not null,
    supplier_filing_date date not null,
    itc_available text not null,
    unique (tenant_id, period, supplier_gstin, invoice_no)
);

alter table book_record add column if not exists doc_type text not null default 'invoice';
alter table portal_record add column if not exists doc_type text not null default 'invoice';
alter table app_user drop constraint if exists app_user_role_check;
alter table app_user add constraint app_user_role_check check (role in ('owner', 'executive', 'approver', 'ca', 'auditor'));
-- The Excel copy of a GSTR-2B may not say when the supplier filed, and a credit note may carry the same number as an invoice.
alter table portal_record alter column supplier_filing_date drop not null;
alter table portal_record drop constraint if exists portal_record_tenant_id_period_supplier_gstin_invoice_no_key;
create unique index if not exists portal_record_one on portal_record (tenant_id, period, supplier_gstin, doc_type, invoice_no);
-- What the owner said about a supplier's purchases: remembered, so each supplier is asked about once.
create table if not exists purchase_answer (
    tenant_id int not null references tenant(id),
    supplier_key text not null,
    answer text not null,
    answered_by int not null references app_user(id),
    answered_at timestamptz not null default now(),
    primary key (tenant_id, supplier_key)
);
alter table tenant add column if not exists sells_exempt boolean;

-- One row per record per run: the status a record ended with and who it is paired with.
create table if not exists match_status (
    tenant_id int not null references tenant(id),
    side text not null check (side in ('book', 'portal')),
    record_id int not null,
    status text not null check (status in ('reconciled', 'mismatched', 'only_in_books', 'only_on_portal', 'mismatch_in_period')),
    partner_id int,
    tier text,
    duplicate boolean not null default false,
    features jsonb not null default '{}',
    primary key (side, record_id)
);

-- Proposed pairs below the exact tier. Only a person's decision turns one into a pair.
create table if not exists match_proposal (
    id serial primary key,
    tenant_id int not null references tenant(id),
    book_id int not null references book_record(id),
    portal_id int not null references portal_record(id),
    tier text not null,
    score numeric(3,2) not null,
    state text not null default 'pending' check (state in ('pending', 'confirmed', 'rejected')),
    evidence jsonb not null,
    reviewed_by int references app_user(id),
    reviewed_at timestamptz,
    unique (tenant_id, book_id, portal_id)
);

-- Tolerances for the probable tiers, one row per tenant. Amounts in rupees, value_pct as a fraction.
create table if not exists match_settings (
    tenant_id int primary key references tenant(id),
    value_abs numeric(12,2) not null default 1.00 check (value_abs >= 0),
    value_pct numeric(6,4) not null default 0.0050 check (value_pct >= 0 and value_pct <= 0.1),
    date_days int not null default 3 check (date_days >= 0 and date_days <= 31),
    tiers jsonb not null default '["normalised_number", "value_date", "gstin_fix"]'
);

-- Changeable law values. A row with no tenant is the shared starting point; a CA's decision is a copy that belongs to their own company only.
-- Every change is audited. Code reads them through app/rules/table.py.
create table if not exists rule (
    id serial primary key,
    key text not null,
    description text not null,
    value jsonb,
    effective_from date not null,
    effective_to date,
    source_url text not null,
    source_note text not null default '',
    state text not null check (state in ('Verified', 'Unverified lead', 'Stale', 'Conflicting', 'Could not check', 'Needs CA', 'Standard rule')),
    state_reason text not null default '',
    check_by text not null default 'ca',
    verified_by int references app_user(id),
    verified_at timestamptz,
    verified_source text,
    retired_at timestamptz,
    unique (key, effective_from),
    -- Verified means a named person looked at a named source. Nothing else can produce it.
    check (state <> 'Verified' or (verified_by is not null and verified_at is not null and coalesce(trim(verified_source), '') <> ''))
);
alter table rule add column if not exists tenant_id int references tenant(id);
alter table rule drop constraint if exists rule_state_check;
alter table rule add constraint rule_state_check check (state in ('Verified', 'Unverified lead', 'Stale', 'Conflicting', 'Could not check', 'Needs CA', 'Standard rule'));
alter table rule drop constraint if exists rule_key_effective_from_key;
create unique index if not exists rule_one on rule (tenant_id, key, effective_from) nulls not distinct;
create table if not exists rule_event (
    id serial primary key,
    rule_id int not null references rule(id) on delete cascade,
    outcome text not null check (outcome in ('confirmed', 'rejected', 'revised')),
    by_user int not null references app_user(id),
    at timestamptz not null default now(),
    source_checked text,
    note text,
    old_value jsonb,
    new_value jsonb
);
-- Before rules belonged to a company, one CA's decision changed them for everyone. Give each such row to the company whose CA decided it.
update rule r set tenant_id = u.tenant_id from rule_event e join app_user u on u.id = e.by_user where e.rule_id = r.id and r.tenant_id is null;

-- Cut-offs for routing a model's answer. Provisional until calibration (ticket 11) sets them from held-out data.
create table if not exists router_threshold (
    head text primary key,
    high numeric(5,4) not null check (high between 0 and 1),
    low numeric(5,4) not null check (low between 0 and 1),
    provisional boolean not null default true,
    set_by int references app_user(id),
    set_at timestamptz,
    check (low <= high)
);
insert into router_threshold (head, high, low) values ('cause', 0.9000, 0.6000) on conflict do nothing;
alter table router_threshold add column if not exists model_version text;
alter table router_threshold add column if not exists calibrated_at timestamptz;

-- Tenant model slots. The key is encrypted; no endpoint returns it.
create table if not exists model_slot (
    tenant_id int not null references tenant(id),
    slot text not null check (slot in ('strong', 'small', 'vision')),
    provider text not null check (provider in ('anthropic', 'openai', 'openrouter', 'compatible')),
    base_url text,
    model text not null,
    key_cipher text not null,
    capability_ok boolean not null default false,
    capability_detail text,
    enabled boolean not null default false,
    checked_at timestamptz,
    updated_by int references app_user(id),
    primary key (tenant_id, slot),
    check (not enabled or capability_ok)
);
create table if not exists slot_call (
    id serial primary key,
    tenant_id int not null references tenant(id),
    slot text not null,
    provider text not null,
    model text not null,
    model_version text not null,
    purpose text not null,
    ok boolean not null,
    latency_ms int not null,
    error text,
    created_at timestamptz not null default now()
);
-- Credit still unresolved at month end, kept under the month it first appeared in.
create table if not exists carry_item (
    tenant_id int not null references tenant(id),
    book_id int not null,
    origin_period text not null,
    amount numeric(14,2) not null,
    last_period text not null,
    state text not null default 'open' check (state in ('open', 'resolved')),
    resolved_period text,
    primary key (tenant_id, book_id)
);
-- Law corpus: official documents snapshotted with source, fetch date and effective window. Vectors live in Qdrant, keyed by chunk id.
create table if not exists source_doc (
    id serial primary key,
    url text not null,
    host text not null,
    kind text not null,
    title text not null,
    content_hash text not null,
    text text not null,
    fetched_at timestamptz not null,
    effective_from date not null,
    effective_to date,
    fixture boolean not null default false,
    tenant_id int references tenant(id),
    unique (url, content_hash)
);
alter table source_doc add column if not exists tenant_id int references tenant(id);

-- Company policy: every change is a new full snapshot, so history is never overwritten.
create table if not exists policy_version (
    tenant_id int not null references tenant(id),
    version int not null,
    entries jsonb not null,
    reason text,
    changed_by int references app_user(id),
    changed_role text not null,
    changed_at timestamptz not null default now(),
    primary key (tenant_id, version)
);
create table if not exists chunk (
    id serial primary key,
    doc_id int not null references source_doc(id) on delete cascade,
    ord int not null,
    text text not null,
    section_ref text
);
create table if not exists fetch_log (
    id serial primary key,
    host text not null,
    at timestamptz not null default now()
);
-- Freshness monitor: official pages the CA asked us to watch, the changes found, and proposed rule changes (proposals only).
create table if not exists watch (
    id serial primary key,
    url text not null unique,
    label text not null,
    kind text not null,
    rule_keys jsonb not null default '[]',
    specs jsonb not null default '[]',
    added_by int references app_user(id),
    last_checked_at timestamptz,
    last_result text
);
create table if not exists doc_change (
    id serial primary key,
    watch_id int not null references watch(id) on delete cascade,
    old_doc_id int not null references source_doc(id) on delete cascade,
    new_doc_id int not null references source_doc(id) on delete cascade,
    detected_at timestamptz not null default now(),
    added jsonb not null,
    removed jsonb not null,
    note text
);
create table if not exists change_proposal (
    id serial primary key,
    change_id int not null references doc_change(id) on delete cascade,
    rule_key text not null,
    proposed_value jsonb not null,
    passage text not null,
    chunk_id int not null,
    source text not null check (source in ('model', 'person')),
    model_version text,
    status text not null default 'proposed' check (status in ('proposed', 'approved', 'rejected')),
    decided_by int references app_user(id),
    decided_at timestamptz,
    note text,
    new_rule_id int
);
create table if not exists lead (
    id serial primary key,
    url text not null unique,
    host text not null,
    title text,
    snippet text,
    official boolean not null,
    state text not null default 'Unverified lead',
    query text,
    found_at timestamptz not null default now(),
    found_by int references app_user(id)
);
-- Eligibility: a person-confirmed ledger-to-category mapping beats every model proposal. One row per ledger.
alter table book_record add column if not exists narration text;
create table if not exists expense_category_map (
    tenant_id int not null references tenant(id),
    ledger_key text not null,
    ledger text not null,
    category text not null,
    note text,
    set_by int references app_user(id),
    set_role text not null,
    set_at timestamptz not null default now(),
    primary key (tenant_id, ledger_key)
);
create table if not exists eligibility_result (
    tenant_id int not null references tenant(id),
    book_id int not null references book_record(id) on delete cascade,
    check_name text not null default 'blocked_credit',
    period text not null,
    category text,
    category_source text not null,
    p numeric(6,5),
    route text,
    outcome text not null,
    amount numeric(14,2) not null,
    rule_key text not null,
    rule_state text not null,
    state text not null,
    citation jsonb,
    reasons jsonb not null,
    run_at timestamptz not null default now(),
    primary key (tenant_id, book_id, check_name)
);
-- Payments to suppliers. A bank line is only a lead until a person links it; linking writes a payment row that names who did it.
create table if not exists payment (
    id serial primary key,
    tenant_id int not null references tenant(id),
    book_id int not null references book_record(id) on delete cascade,
    paid_on date not null,
    amount numeric(14,2) not null check (amount > 0),
    mode text,
    source text not null check (source in ('ledger', 'bank_line', 'synthetic')),
    linked_by int references app_user(id),
    bank_line_id int,
    created_at timestamptz not null default now()
);
create table if not exists bank_line (
    id serial primary key,
    tenant_id int not null references tenant(id),
    line_date date not null,
    amount numeric(14,2) not null,
    narration text not null default '',
    suggested_book_id int,
    state text not null default 'Unverified lead' check (state in ('Unverified lead', 'Linked')),
    linked_book_id int,
    linked_by int references app_user(id),
    linked_at timestamptz
);
-- What we know about whether a supplier has paid the tax on its invoices (paid_on null means not paid).
create table if not exists supplier_tax_status (
    tenant_id int not null references tenant(id),
    supplier_gstin text not null,
    paid_on date,
    note text,
    set_by int references app_user(id),
    set_at timestamptz not null default now(),
    primary key (tenant_id, supplier_gstin)
);
-- Customs (ICEGATE) records for imports, and what was recognised among the books' unmatched entries.
create table if not exists import_record (
    id serial primary key,
    tenant_id int not null references tenant(id),
    boe_no text not null,
    icegate_date date not null,
    igst numeric(14,2) not null check (igst >= 0),
    unique (tenant_id, boe_no)
);
create table if not exists rcm_result (
    tenant_id int not null references tenant(id),
    book_id int primary key references book_record(id) on delete cascade,
    kind text not null check (kind in ('import', 'rcm')),
    source text not null,
    p numeric(5,4),
    rule_key text,
    state text not null,
    reason text not null default '',
    run_at timestamptz not null default now()
);
-- Scope and part-D inputs. recipient_gstin: null means the company's own number, empty means no buyer number was on the invoice.
alter table tenant add column if not exists registration text not null default 'regular' check (registration in ('regular', 'composition', 'unregistered'));
alter table book_record add column if not exists recipient_gstin text;
create table if not exists common_ledger (
    tenant_id int not null references tenant(id),
    ledger text not null,
    kind text not null check (kind in ('input', 'capital')),
    primary key (tenant_id, ledger)
);
create table if not exists mixed_use_input (
    tenant_id int not null references tenant(id),
    period text not null,
    exempt_turnover numeric(16,2) not null check (exempt_turnover >= 0),
    total_turnover numeric(16,2) not null check (total_turnover > 0),
    non_business_percent numeric(5,2) not null default 0 check (non_business_percent between 0 and 100),
    set_by int references app_user(id),
    primary key (tenant_id, period),
    check (exempt_turnover <= total_turnover)
);
create table if not exists worksheet_signoff (
    tenant_id int not null references tenant(id),
    period text not null,
    kind text not null,
    signed_by int not null references app_user(id),
    signed_at timestamptz not null default now(),
    snapshot jsonb not null,
    primary key (tenant_id, period, kind)
);
-- Intake: files, the saved per-company column mapping, and every row with its checks. A row with a flag waits for a person.
create table if not exists intake_file (
    id serial primary key,
    tenant_id int not null references tenant(id),
    name text not null,
    kind text not null,
    sha256 text not null,
    period text not null,
    received_by int references app_user(id),
    received_at timestamptz not null default now(),
    unique (tenant_id, sha256, period)
);
create table if not exists column_map (
    tenant_id int not null references tenant(id),
    header text not null,
    field text not null,
    confirmed_by int references app_user(id),
    primary key (tenant_id, header)
);
create table if not exists intake_row (
    id serial primary key,
    file_id int not null references intake_file(id) on delete cascade,
    tenant_id int not null references tenant(id),
    row_no int not null,
    raw jsonb not null,
    record jsonb not null,
    flags jsonb not null default '[]',
    state text not null check (state in ('clean', 'review', 'accepted', 'rejected')),
    book_id int references book_record(id) on delete set null,
    decided_by int references app_user(id)
);
-- Photos of bills live in the company's own rows and are served only to that company. Each read field keeps its place on the image.
create table if not exists intake_image (
    id serial primary key,
    tenant_id int not null references tenant(id),
    file_id int references intake_file(id) on delete cascade,
    media_type text not null,
    sha256 text not null,
    data bytea not null,
    unique (tenant_id, sha256)
);
create table if not exists extracted_field (
    id serial primary key,
    tenant_id int not null references tenant(id),
    row_id int not null references intake_row(id) on delete cascade,
    image_id int not null references intake_image(id) on delete cascade,
    name text not null,
    value text,
    confidence numeric(5,4) not null,
    trust numeric(5,4) not null,
    page int not null default 1,
    bbox jsonb,
    validation jsonb not null default '[]',
    review_state text not null default 'open' check (review_state in ('trusted', 'open', 'confirmed', 'rejected'))
);
-- Suppliers, the early-alert feed (simulated unless a legitimate source is confirmed), and the monthly chase list.
create table if not exists supplier (
    tenant_id int not null references tenant(id),
    gstin text not null,
    scheme text not null default 'regular' check (scheme in ('regular', 'composition')),
    status text not null default 'unknown' check (status in ('active', 'cancelled', 'unknown')),
    status_state text not null default 'Could not check',
    status_source text,
    frequency text not null default 'monthly' check (frequency in ('monthly', 'quarterly')),
    einvoice_mandated boolean not null default false,
    primary key (tenant_id, gstin)
);
create table if not exists supplier_filing (
    tenant_id int not null references tenant(id),
    gstin text not null,
    period text not null,
    state text not null check (state in ('filed', 'not_filed', 'unknown')),
    filed_on date,
    source text not null default 'simulated',
    as_of date not null,
    primary key (tenant_id, gstin, period)
);
create table if not exists eway_bill (
    tenant_id int not null references tenant(id),
    supplier_gstin text not null,
    invoice_no text not null,
    number text not null,
    primary key (tenant_id, supplier_gstin, invoice_no)
);
create table if not exists chase_setting (
    tenant_id int primary key references tenant(id),
    early_alert_day int not null default 9 check (early_alert_day between 1 and 28)
);
create table if not exists chase_item (
    id serial primary key,
    tenant_id int not null references tenant(id),
    period text not null,
    supplier_gstin text not null,
    supplier_name text not null,
    ask_type text not null,
    invoices jsonb not null,
    at_stake numeric(16,2) not null,
    risk numeric(5,4) not null,
    reasons jsonb not null default '[]',
    flags jsonb not null default '[]',
    feed_state text not null,
    state text not null default 'proposed',
    simulated boolean not null default true,
    unique (tenant_id, period, supplier_gstin, ask_type)
);
alter table book_record add column if not exists irn text;
-- Chase messages: drafts for a person to edit, approve and send through their own channel. The system never sends.
alter table chase_setting add column if not exists language text not null default 'en' check (language in ('en', 'hi'));
alter table chase_setting add column if not exists tone text not null default 'polite' check (tone in ('polite', 'firm'));
alter table chase_setting add column if not exists sender text not null default 'Accounts team';
create table if not exists chase_message (
    id serial primary key,
    tenant_id int not null references tenant(id),
    chase_item_id int not null references chase_item(id) on delete cascade,
    language text not null,
    body text not null,
    state text not null default 'draft' check (state in ('draft', 'edited', 'approved', 'copied')),
    source text not null,
    model_version text,
    problems jsonb not null default '[]',
    approved_by int references app_user(id),
    approved_at timestamptz,
    created_at timestamptz not null default now()
);
create table if not exists chase_message_event (
    id serial primary key,
    message_id int not null references chase_message(id) on delete cascade,
    tenant_id int not null references tenant(id),
    event text not null,
    actor text not null,
    role text not null,
    body text,
    note text,
    at timestamptz not null default now()
);
-- Notices: a notice about excess credit, recomputed across months. Nothing is filed or replied to by the system.
create table if not exists notice (
    id serial primary key,
    tenant_id int not null references tenant(id),
    type text not null,
    period text not null,
    head text not null check (head in ('total', 'igst', 'cgst', 'sgst')),
    served_on date,
    deadline date,
    deadline_source text not null default 'none',
    stated_excess numeric(14,2),
    invoices jsonb not null default '[]',
    gaps jsonb not null default '[]',
    recomputed_at timestamptz,
    created_by text not null,
    created_at timestamptz not null default now()
);
create table if not exists notice_recompute (
    notice_id int not null references notice(id) on delete cascade,
    period text not null,
    claimed numeric(14,2) not null,
    supported numeric(14,2) not null,
    excess numeric(14,2) not null,
    unclaimed numeric(14,2) not null,
    primary key (notice_id, period)
);
alter table notice add column if not exists text text;
alter table notice add column if not exists parsed jsonb;
alter table notice add column if not exists file_sha text;
create table if not exists reply_draft (
    id serial primary key,
    tenant_id int not null references tenant(id),
    notice_id int not null references notice(id) on delete cascade,
    body text not null,
    citations jsonb not null default '[]',
    problems jsonb not null default '[]',
    state text not null default 'draft' check (state in ('draft', 'ready')),
    created_by text not null,
    edited_by text,
    marked_by text,
    marked_at timestamptz,
    created_at timestamptz not null default now()
);
-- Evidence a person has linked to an invoice (receipt records, delivery proof, a chosen bank line, a document reference).
create table if not exists exhibit (
    id serial primary key,
    tenant_id int not null references tenant(id),
    book_id int not null references book_record(id) on delete cascade,
    kind text not null check (kind in ('tax_invoice', 'payment', 'delivery', 'receipt')),
    ref text not null,
    note text,
    state text not null default 'Verified',
    linked_by text not null,
    linked_at timestamptz not null default now(),
    unique (tenant_id, book_id, kind, ref)
);
-- Daily limits on model use for one company (UTC day). Null means no limit.
create table if not exists ops_setting (
    tenant_id int primary key references tenant(id),
    daily_slot_calls int check (daily_slot_calls is null or daily_slot_calls >= 0),
    updated_by text,
    updated_at timestamptz not null default now()
);
-- The approver's recorded decision on one supplier record. A record only: nothing is sent to the portal.
create table if not exists ims_decision (
    tenant_id int not null references tenant(id),
    portal_id int not null,
    decision text not null check (decision in ('accept', 'reject', 'pending')),
    note text,
    recommendation text,
    decided_by int references app_user(id),
    decided_role text not null,
    decided_at timestamptz not null default now(),
    primary key (tenant_id, portal_id)
);
alter table slot_call add column if not exists tokens_in int;
alter table slot_call add column if not exists tokens_out int;
-- A call on the app owner's key, which has a daily limit across all companies.
alter table slot_call add column if not exists shared boolean not null default false;

-- Latest LLM-only baseline run per tenant: the tenant's own strong model, no System 1, scored on synthetic cases.
create table if not exists llm_baseline (
    id serial primary key,
    tenant_id int not null references tenant(id),
    model_version text not null,
    result jsonb not null,
    created_at timestamptz not null default now()
);

-- One explanation per exception: the proposed cause, how it was reached, what it cites, and what a person decided.
create table if not exists explanation (
    id serial primary key,
    tenant_id int not null references tenant(id),
    period text not null,
    book_id int not null references book_record(id),
    cause text not null,
    p numeric(6,5) not null,
    route text not null,
    model text not null,
    queue text not null check (queue in ('proposal', 'second_opinion', 'human')),
    queue_reason text not null,
    evidence jsonb not null,
    supplied jsonb not null,
    action text not null,
    high numeric(5,4) not null,
    low numeric(5,4) not null,
    provisional boolean not null,
    state text not null default 'pending' check (state in ('pending', 'accepted', 'edited', 'rejected')),
    final_cause text,
    final_action text,
    note text,
    reviewed_by int references app_user(id),
    reviewed_at timestamptz,
    created_at timestamptz not null default now(),
    unique (tenant_id, book_id)
);
alter table explanation drop constraint if exists explanation_book_id_fkey;
alter table explanation add constraint explanation_book_id_fkey foreign key (book_id) references book_record(id) on delete cascade;
alter table explanation add column if not exists opinion jsonb;
alter table explanation add column if not exists narration jsonb;

-- Planted ground truth for synthetic data. Only the scorer reads this table.
create table if not exists world_truth (
    id serial primary key,
    tenant_id int not null references tenant(id),
    period text not null,
    book_row int not null,
    portal_ctin text,
    portal_inum text,
    primary_cause text not null,
    secondary_causes jsonb not null,
    correct_action text not null,
    detail jsonb not null,
    unique (tenant_id, period, book_row)
);

create table if not exists audit_event (
    id bigserial primary key,
    at timestamptz not null default now(),
    tenant_id int not null references tenant(id),
    actor_id int references app_user(id),
    actor_email text not null,
    role text not null,
    action text not null,
    object_type text not null,
    object_id text not null,
    before jsonb,
    after jsonb
);

-- People: must_change marks a one-time password; active = false closes someone's access to the company they were added to first.
alter table app_user add column if not exists must_change boolean not null default false;
alter table app_user add column if not exists active boolean not null default true;
-- Access to further companies (each GST number is one company here) with the same login.
create table if not exists membership (
    user_id int not null references app_user(id),
    tenant_id int not null references tenant(id),
    role text not null,
    primary key (user_id, tenant_id)
);
alter table membership drop constraint if exists membership_role_check;
alter table membership add constraint membership_role_check check (role in ('owner', 'executive', 'approver', 'ca', 'auditor'));
-- An auditor sees only these months of a company; none listed means every month.
create table if not exists auditor_month (
    user_id int not null references app_user(id),
    tenant_id int not null references tenant(id),
    period text not null,
    primary key (user_id, tenant_id, period)
);
-- A supplier answers a chase message through a private link that opens nothing else.
alter table chase_message add column if not exists reply_token text unique;
alter table chase_message add column if not exists reply_until date;
alter table notice drop constraint if exists notice_type_check;
alter table notice add constraint notice_type_check check (type in ('DRC-01C', 'ASMT-10', 'DRC-01'));
create table if not exists supplier_reply (
    id serial primary key,
    chase_item_id int not null references chase_item(id) on delete cascade,
    answer text not null check (answer in ('filed', 'will_file', 'not_ours')),
    filed_on date,
    as_filed text,
    note text,
    at timestamptz not null default now()
);
-- The law change and its proposed value are shared; each company's CA decides it for their own company only (ADR 0009).
-- change_proposal's own status and decided_* columns are left from before and no longer read.
create table if not exists proposal_decision (
    proposal_id int not null references change_proposal(id) on delete cascade,
    tenant_id int not null references tenant(id),
    status text not null check (status in ('approved', 'rejected')),
    decided_by int not null references app_user(id),
    decided_at timestamptz not null default now(),
    note text,
    new_rule_id int,
    primary key (proposal_id, tenant_id)
);
insert into proposal_decision (proposal_id, tenant_id, status, decided_by, decided_at, note, new_rule_id)
    select p.id, u.tenant_id, p.status, p.decided_by, coalesce(p.decided_at, now()), p.note, p.new_rule_id from change_proposal p join app_user u on u.id = p.decided_by
    where p.status <> 'proposed' on conflict do nothing;
-- Wrong passwords per email, to stop password guessing. Rows older than a day are cleared as new ones come in.
create table if not exists login_failure (
    email text not null,
    at timestamptz not null default now()
);
create index if not exists login_failure_email on login_failure (email, at);
-- Someone who already signs in for another company joins a new one only once they say yes; until then it opens nothing.
alter table membership add column if not exists accepted boolean not null default true;
-- Hash of the code the owner hands to the person: whoever merely registered the email first never receives it.
alter table membership add column if not exists join_code text;
create or replace view team_member as
    select id as user_id, tenant_id, email, role, must_change from app_user where active
    union all select m.user_id, m.tenant_id, u.email, m.role, u.must_change from membership m join app_user u on u.id = m.user_id where m.accepted;
-- Who loaded or changed a month's data: they do not also sign it off while someone else can.
create table if not exists month_change (
    tenant_id int not null references tenant(id),
    period text not null,
    user_id int not null references app_user(id),
    primary key (tenant_id, period, user_id)
);
-- What people have decided about one bill that differs, who is working on it and by when. basis is what the bill looked like when it was
-- settled: a "carry" or "accept" stops counting once the two sides change.
create table if not exists work_item (
    tenant_id int not null references tenant(id),
    side text not null check (side in ('book', 'portal')),
    record_id int not null,
    assignee int references app_user(id),
    due_on date,
    resolution text check (resolution in ('carry', 'accept', 'not_claiming', 'not_ours')),
    basis text,
    note text,
    resolved_by int references app_user(id),
    resolved_at timestamptz,
    primary key (side, record_id)
);
create table if not exists work_comment (
    id serial primary key,
    tenant_id int not null references tenant(id),
    side text not null,
    record_id int not null,
    body text not null,
    by_user int not null references app_user(id),
    at timestamptz not null default now()
);
create index if not exists work_comment_on on work_comment (side, record_id);

-- One row per bill per side: where matching left it and what people decided. The one place that says whether a bill still needs work.
drop view if exists bill_state;
create view bill_state as
select x.*, w.resolution, w.assignee, w.due_on, w.note, w.resolved_by, w.resolved_at,
       x.status <> 'reconciled' and coalesce(w.resolution in ('not_claiming', 'not_ours') or w.basis = x.basis or d.decision = 'reject', false) as settled,
       -- two sides in different months but with the same amounts settle themselves: the credit is taken in the later month
       x.status <> 'reconciled' and not (x.status = 'mismatch_in_period' and not x.features ? 'deltas')
         and not coalesce(w.resolution in ('not_claiming', 'not_ours') or w.basis = x.basis or d.decision = 'reject', false) as needs_work
from (
    select s.tenant_id, s.side, s.record_id, r.period, r.doc_type, s.status, s.duplicate, s.partner_id, s.features, r.taxable, r.igst + r.cgst + r.sgst as tax,
           concat_ws('|', s.status, s.duplicate, r.taxable, r.igst + r.cgst + r.sgst, p.taxable, p.igst + p.cgst + p.sgst) as basis,
           exists (select 1 from rcm_result c where c.book_id = r.id) as rcm
    from match_status s join book_record r on s.side = 'book' and r.id = s.record_id left join portal_record p on p.id = s.partner_id
    union all
    select s.tenant_id, s.side, s.record_id, r.period, r.doc_type, s.status, s.duplicate, s.partner_id, s.features, r.taxable, r.igst + r.cgst + r.sgst,
           concat_ws('|', s.status, s.duplicate, r.taxable, r.igst + r.cgst + r.sgst), false
    from match_status s join portal_record r on s.side = 'portal' and r.id = s.record_id
) x
left join work_item w on w.side = x.side and w.record_id = x.record_id
left join ims_decision d on x.side = 'portal' and d.tenant_id = x.tenant_id and d.portal_id = x.record_id;

create or replace function audit_is_append_only() returns trigger as $$
begin raise exception 'audit_event is append-only'; end $$ language plpgsql;

drop trigger if exists audit_no_change on audit_event;
create trigger audit_no_change before update or delete on audit_event
    for each row execute function audit_is_append_only();
drop trigger if exists audit_no_truncate on audit_event;
create trigger audit_no_truncate before truncate on audit_event
    for each statement execute function audit_is_append_only();
"""
# shortcut: the app connects as the table owner, so a privileged person could drop the triggers.
# Upgrade: a separate database role for the app without ownership, before any real deployment.

SEED_TENANTS = {"Demo A": ("a.test", 812), "Demo B": ("b.test", 640)}


def connect():
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init():
    from .auth import hash_password
    from .match.run import run_matching
    from .rules.table import seed as seed_rules
    from .world.load import ensure_world

    with connect() as conn:
        conn.execute("select pg_advisory_xact_lock(hashtext('schema'))")  # several copies start at once; one applies the schema at a time
        fresh = conn.execute("select to_regclass('month_change') is null as x").fetchone()["x"]
        conn.execute(SCHEMA)
        if fresh:  # months loaded before this was recorded
            conn.execute("insert into month_change select distinct tenant_id, period, received_by from intake_file where received_by is not null on conflict do nothing")
        if os.environ.get("SEED_DEMO") == "1" and not DEV_PASSWORD:
            raise RuntimeError("SEED_DEMO=1 needs DEMO_PASSWORD, the password for the demo logins")
        demo = SEED_TENANTS if os.environ.get("SEED_DEMO") == "1" else {}
        for seed, (name, (domain, invoices)) in enumerate(demo.items(), 1):
            conn.execute("insert into tenant (name) values (%s) on conflict do nothing", (name,))
            tid = conn.execute("select id from tenant where name = %s", (name,)).fetchone()["id"]
            conn.execute(
                "insert into month (tenant_id, period, status, invoice_count) values (%s, '2026-11', 'open', %s) on conflict do nothing",
                (tid, invoices),
            )
            ensure_world(conn, tid, seed, invoices)
            if not conn.execute("select 1 from match_status where tenant_id = %s limit 1", (tid,)).fetchone():
                run_matching(conn, tid)
            for role in ("executive", "approver", "ca"):
                email = f"{role}@{domain}"
                if not conn.execute("select 1 from app_user where email = %s", (email,)).fetchone():
                    conn.execute(
                        "insert into app_user (tenant_id, email, role, password_hash) values (%s, %s, %s, %s)",
                        (tid, email, role, hash_password(DEV_PASSWORD)),
                    )
                else:  # dev seed only: a changed DEMO_PASSWORD takes effect on the next start
                    conn.execute("update app_user set password_hash = %s where email = %s", (hash_password(DEV_PASSWORD), email))
        seed_rules(conn)
