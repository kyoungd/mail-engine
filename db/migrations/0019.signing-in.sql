-- Signing in (implementation-plan.md 7.1). Nobody signs themselves up: a row in
-- `users` is an address the operator allowed (jobs/users_cli.py). A sign-in link and
-- a session are kept only as the SHA-256 of their token.
-- Writers: service/auth.py. Readers: service/auth.py only. The read-only role, which
-- otherwise reads every table, is refused on all three.
create table users (
    id uuid primary key default gen_random_uuid(),
    email text not null unique check (email = lower(email)),
    created_at timestamptz not null default now()
);

create table login_links (
    id uuid primary key default gen_random_uuid(),
    token_hash text not null unique,
    user_id uuid not null references users (id) on delete cascade,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    used_at timestamptz
);
create index login_links_user_created on login_links (user_id, created_at);

create table sessions (
    id uuid primary key default gen_random_uuid(),
    token_hash text not null unique,
    user_id uuid not null references users (id) on delete cascade,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null,
    ended_at timestamptz
);

revoke all on users, login_links, sessions from me_user_ro;
