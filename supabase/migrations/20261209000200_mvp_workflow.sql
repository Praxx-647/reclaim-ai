-- Additive MVP workflow schema for Phases 4-8 (non-destructive).

alter table public.reclaim_reports
  add column if not exists category text not null default 'Other',
  add column if not exists zone text not null default 'North Library',
  add column if not exists summary text not null default '',
  add column if not exists attributes text not null default '',
  add column if not exists event_time timestamptz not null default now(),
  add column if not exists time_precision text not null default 'approximate',
  add column if not exists investigation_stage text not null default 'queued';

do $$
begin
  if not exists (
    select 1 from pg_constraint where conname = 'reclaim_reports_stage_check'
  ) then
    alter table public.reclaim_reports
      add constraint reclaim_reports_stage_check
      check (investigation_stage in ('queued','extracting','retrieving','evaluating','watching','matched','needs_evidence','failed','closed'));
  end if;
end $$;

create index if not exists reclaim_reports_campus_kind_status
  on public.reclaim_reports(campus_id, kind, status);

create table if not exists reclaim_internal.zones (
  id uuid primary key default gen_random_uuid(),
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  name text not null,
  neighbors text[] not null default '{}',
  unique(campus_id, name)
);

create table if not exists reclaim_internal.collection_points (
  id uuid primary key default gen_random_uuid(),
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  name text not null,
  hours text not null default '09:00-18:00 campus time',
  active boolean not null default true,
  unique(campus_id, name)
);

create table if not exists reclaim_internal.report_photos (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reclaim_reports(id) on delete cascade,
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  object_key text not null unique,
  mime_type text not null check (mime_type in ('image/jpeg', 'image/png')),
  byte_size integer not null check (byte_size > 0 and byte_size <= 8388608),
  width integer,
  height integer,
  state text not null default 'accepted' check (state in ('quarantined','accepted','rejected')),
  revision integer not null default 1,
  created_at timestamptz not null default now()
);

create index if not exists reclaim_report_photos_report
  on reclaim_internal.report_photos(report_id, created_at);

create table if not exists reclaim_internal.evidence_observations (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reclaim_reports(id) on delete cascade,
  source_revision integer not null,
  field text not null,
  value text not null,
  confidence real not null default 0.5,
  provenance text not null default 'text',
  visibility text not null default 'public' check (visibility in ('public','restricted')),
  created_at timestamptz not null default now()
);

create index if not exists reclaim_observations_report
  on reclaim_internal.evidence_observations(report_id, source_revision);

create table if not exists reclaim_internal.report_embeddings (
  id uuid primary key default gen_random_uuid(),
  report_id uuid not null references public.reclaim_reports(id) on delete cascade,
  source_revision integer not null,
  modality text not null check (modality in ('text','image')),
  space_id text not null,
  embedding extensions.vector(768) not null,
  created_at timestamptz not null default now(),
  unique(report_id, source_revision, modality, space_id)
);

create table if not exists reclaim_internal.matches (
  id uuid primary key default gen_random_uuid(),
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  lost_report_id uuid not null references public.reclaim_reports(id) on delete cascade,
  found_report_id uuid not null references public.reclaim_reports(id) on delete cascade,
  lost_revision integer not null,
  found_revision integer not null,
  semantic_score real,
  visual_score real,
  physical_score real,
  location_score real,
  time_score real,
  total_score real not null,
  coverage real not null,
  contradiction text,
  explanation text not null,
  status text not null check (status in ('invited','retained','suppressed','archived')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(lost_report_id, found_report_id)
);

create index if not exists reclaim_matches_lost on reclaim_internal.matches(lost_report_id, total_score desc);
create index if not exists reclaim_matches_found on reclaim_internal.matches(found_report_id, total_score desc);

create table if not exists reclaim_internal.claims (
  id uuid primary key default gen_random_uuid(),
  match_id uuid not null references reclaim_internal.matches(id) on delete cascade,
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  claimant_id uuid not null references public.reclaim_profiles(id),
  status text not null check (status in ('answering','assessing','needs_evidence','review','approved','rejected','withdrawn','fulfilled')),
  questions jsonb not null default '[]'::jsonb,
  answers jsonb,
  assessment jsonb,
  reviewer_id uuid references public.reclaim_profiles(id),
  decision_reason text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique(match_id, claimant_id)
);

create index if not exists reclaim_claims_campus_status on reclaim_internal.claims(campus_id, status);

create table if not exists reclaim_internal.handovers (
  id uuid primary key default gen_random_uuid(),
  claim_id uuid not null unique references reclaim_internal.claims(id) on delete cascade,
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  collection_point text not null,
  pickup_window text not null,
  token_digest text,
  token_attempts integer not null default 0,
  status text not null check (status in ('scheduled','confirmed','expired','cancelled')),
  confirmed_by uuid references public.reclaim_profiles(id),
  confirmed_at timestamptz,
  receipt_id uuid unique,
  created_at timestamptz not null default now()
);

create table if not exists reclaim_internal.notifications (
  id uuid primary key default gen_random_uuid(),
  campus_id uuid not null references reclaim_internal.campuses(id) on delete cascade,
  recipient_id uuid not null references public.reclaim_profiles(id) on delete cascade,
  kind text not null,
  title text not null,
  target text not null,
  read_at timestamptz,
  created_at timestamptz not null default now(),
  unique(recipient_id, target, kind)
);

create index if not exists reclaim_notifications_recipient
  on reclaim_internal.notifications(recipient_id, read_at, created_at desc);

alter table reclaim_internal.workflow_jobs
  add column if not exists payload jsonb not null default '{}'::jsonb,
  add column if not exists attempts integer not null default 0,
  add column if not exists last_error text,
  add column if not exists updated_at timestamptz not null default now();

alter table reclaim_internal.audit_events
  add column if not exists campus_id uuid,
  add column if not exists agent text not null default 'System',
  add column if not exists summary text not null default '',
  add column if not exists outcome text not null default '',
  add column if not exists status text not null default 'done';

alter table reclaim_internal.zones enable row level security;
alter table reclaim_internal.collection_points enable row level security;
alter table reclaim_internal.report_photos enable row level security;
alter table reclaim_internal.evidence_observations enable row level security;
alter table reclaim_internal.report_embeddings enable row level security;
alter table reclaim_internal.matches enable row level security;
alter table reclaim_internal.claims enable row level security;
alter table reclaim_internal.handovers enable row level security;
alter table reclaim_internal.notifications enable row level security;

revoke all on all tables in schema reclaim_internal from public, anon, authenticated;
notify pgrst, 'reload schema';
