create table if not exists projects (
  id text primary key,
  title text not null,
  source_type text not null,
  source_url text,
  language text not null,
  duration_ms integer not null default 0,
  status text not null,
  created_at timestamptz not null,
  updated_at timestamptz not null
);

create table if not exists project_assets (
  project_id text primary key references projects(id) on delete cascade,
  video_url text,
  raw_subtitle_url text,
  normalized_subtitle_url text,
  transcript_json_url text,
  analysis_json_url text,
  view_model_json_url text,
  source_directory text
);

create table if not exists analysis_jobs (
  id text primary key,
  type text not null,
  status text not null,
  project_id text references projects(id) on delete cascade,
  collection_id text,
  payload jsonb not null default '{}'::jsonb,
  error text,
  created_at timestamptz not null,
  updated_at timestamptz not null
);

create table if not exists collections (
  id text primary key,
  title text not null,
  description text,
  created_at timestamptz not null,
  updated_at timestamptz not null
);

create table if not exists collection_items (
  collection_id text references collections(id) on delete cascade,
  project_id text references projects(id) on delete cascade,
  position integer not null default 0,
  primary key (collection_id, project_id)
);
