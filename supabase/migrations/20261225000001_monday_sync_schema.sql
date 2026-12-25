-- MONDAY Two-Way E2E Sync Schema (Supabase Postgres)
-- Every synced payload is encrypted on-device before upload.

create extension if not exists "pgcrypto";

create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- Standard E2E sync tables (1.3 contract)
do $$
declare
  tbl text;
  tables text[] := array[
    'notes',
    'tasks',
    'reminders',
    'calendar_events',
    'expenses',
    'history_sessions',
    'history_messages',
    'memories',
    'dictation_vocab',
    'dictation_replacements',
    'settings_shared',
    'app_connections_meta',
    'files_meta'
  ];
begin
  foreach tbl in array tables loop
    execute format('
      create table if not exists public.%I (
        id uuid primary key default gen_random_uuid(),
        user_id uuid not null references auth.users(id) on delete cascade,
        payload text not null,
        updated_at timestamptz not null default now(),
        client_updated_at bigint not null,
        device_id text not null,
        version integer not null default 1,
        deleted boolean not null default false
      );', tbl);

    execute format('create index if not exists %I on public.%I (user_id, client_updated_at desc);', tbl || '_user_updated_idx', tbl);
    execute format('drop trigger if exists %I on public.%I;', tbl || '_set_updated_at', tbl);
    execute format('create trigger %I before update on public.%I for each row execute function public.set_updated_at();', tbl || '_set_updated_at', tbl);
    execute format('alter table public.%I enable row level security;', tbl);

    execute format('drop policy if exists %I on public.%I;', tbl || '_owner_all', tbl);
    execute format('create policy %I on public.%I for all using (auth.uid() = user_id) with check (auth.uid() = user_id);', tbl || '_owner_all', tbl);
  end loop;
end $$;

-- Devices registry (metadata + FCM push token, never private OAuth tokens)
create table if not exists public.devices (
  id text primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  platform text not null,
  push_token text,
  last_seen_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  deleted boolean not null default false
);
create index if not exists devices_user_idx on public.devices (user_id, last_seen_at desc);
alter table public.devices enable row level security;
drop policy if exists devices_owner_all on public.devices;
create policy devices_owner_all on public.devices
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Cross-device remote commands (1.4 contract)
create table if not exists public.commands (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  target_device text not null,
  tool text not null,
  args text not null, -- E2E encrypted args JSON
  requires_confirm boolean not null default true,
  status text not null default 'pending',
  result text,
  created_at timestamptz not null default now(),
  expires_at timestamptz not null default (now() + interval '2 minutes'),
  updated_at timestamptz not null default now()
);
create index if not exists commands_target_idx on public.commands (user_id, target_device, status, created_at desc);
alter table public.commands enable row level security;
drop policy if exists commands_owner_all on public.commands;
create policy commands_owner_all on public.commands
  for all using (auth.uid() = user_id) with check (auth.uid() = user_id);

-- Enable Supabase Realtime for all sync tables
do $$
declare
  tbl text;
  rt_tables text[] := array[
    'notes',
    'tasks',
    'reminders',
    'calendar_events',
    'expenses',
    'history_sessions',
    'history_messages',
    'memories',
    'dictation_vocab',
    'dictation_replacements',
    'settings_shared',
    'app_connections_meta',
    'files_meta',
    'devices',
    'commands'
  ];
begin
  foreach tbl in array rt_tables loop
    begin
      execute format('alter publication supabase_realtime add table public.%I;', tbl);
    exception when duplicate_object then
      null;
    end;
  end loop;
end $$;
