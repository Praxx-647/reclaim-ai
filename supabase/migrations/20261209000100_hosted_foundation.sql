-- Additive foundation for the confirmed, synthetic-only development project.
create extension if not exists vector with schema extensions;

create schema reclaim_internal;
revoke all on schema reclaim_internal from public, anon, authenticated;
create table reclaim_internal.campuses (
  id uuid primary key default gen_random_uuid(), name text not null unique
);
create table public.reclaim_profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  campus_id uuid not null references reclaim_internal.campuses(id),
  display_name text not null check (length(display_name) between 1 and 100),
  role text not null default 'user' check (role in ('user','admin')),
  locale text not null default 'en',
  unique(id,campus_id)
);
create table public.reclaim_reports (
  id uuid primary key default gen_random_uuid(),
  campus_id uuid not null references reclaim_internal.campuses(id),
  author_id uuid not null, reviewer_id uuid,
  kind text not null check(kind in ('lost','found')),
  name text not null check(length(name) between 1 and 100),
  status text not null default 'draft' check(status in ('draft','open','invalid','cancelled','recovered')),
  revision integer not null default 1 check(revision > 0),
  created_at timestamptz not null default now(),
  foreign key(author_id,campus_id) references public.reclaim_profiles(id,campus_id),
  foreign key(reviewer_id,campus_id) references public.reclaim_profiles(id,campus_id)
);
create index reclaim_reports_author_id on public.reclaim_reports(author_id,id);
create index reclaim_reports_reviewer_id on public.reclaim_reports(reviewer_id,id);
create table reclaim_internal.private_evidence (
 id uuid primary key default gen_random_uuid(), report_id uuid not null references public.reclaim_reports(id),
 detail text not null, created_at timestamptz not null default now()
);
create table reclaim_internal.workflow_jobs (
 id uuid primary key default gen_random_uuid(), report_id uuid not null references public.reclaim_reports(id),
 task text not null, source_revision integer not null, state text not null default 'ready'
 check(state in ('ready','running','retry_wait','done','dead','superseded')),
 run_after timestamptz not null default now(), lease_until timestamptz, fence bigint not null default 0,
 unique(task,report_id,source_revision)
);
create index reclaim_ready_jobs on reclaim_internal.workflow_jobs(state,run_after);
create table reclaim_internal.audit_events (
 id uuid primary key default gen_random_uuid(), report_id uuid references public.reclaim_reports(id),
 action text not null, created_at timestamptz not null default now()
);
alter table public.reclaim_profiles enable row level security;
alter table public.reclaim_reports enable row level security;
alter table reclaim_internal.private_evidence enable row level security;
alter table reclaim_internal.workflow_jobs enable row level security;
alter table reclaim_internal.audit_events enable row level security;
alter table reclaim_internal.campuses enable row level security;
revoke all on all tables in schema reclaim_internal from public, anon, authenticated;
revoke all on public.reclaim_profiles, public.reclaim_reports from public, anon, authenticated;
grant select on public.reclaim_profiles, public.reclaim_reports to authenticated;
create policy reclaim_self_profile on public.reclaim_profiles for select to authenticated
using (id=(select auth.uid()));
create policy reclaim_report_reader on public.reclaim_reports for select to authenticated
using (exists (select 1 from public.reclaim_profiles p where p.id=(select auth.uid())
  and p.campus_id=reclaim_reports.campus_id and
  (author_id=p.id or (p.role='admin' and reviewer_id=p.id))));

insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types)
values ('reclaim-evidence','reclaim-evidence',false,8388608,array['image/jpeg','image/png']);
-- Fence this bucket even if there are permissive policies for another application.
create policy reclaim_private_objects on storage.objects as restrictive for all to anon, authenticated
using (bucket_id <> 'reclaim-evidence') with check (bucket_id <> 'reclaim-evidence');
notify pgrst, 'reload schema';
