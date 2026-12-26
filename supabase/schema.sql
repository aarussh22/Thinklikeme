-- =====================================================================
--  Think Like Me — Daily Challenge database
--  Paste this whole file into Supabase → SQL Editor → Run. Safe to re-run.
--
--  How it stays fair:
--  * The tables are locked (row level security, no policies). Visitors
--    can only call the four functions at the bottom: start_challenge,
--    play_move, get_state, leaderboard.
--  * Answers never leave the database. The browser sends one move at a
--    time and only hears "correct" or "wrong".
--  * The database runs the clock. One attempt per email per day, and at
--    most 3 attempts per internet connection per day.
--  * Open 12:00 AM – 8:00 PM Toronto time.
-- =====================================================================

create extension if not exists pgcrypto;

-- ---------- Tables ----------

create table if not exists public.daily_puzzles (
  day        date     not null,
  idx        smallint not null check (idx between 1 and 10),
  puzzle_id  text     not null,           -- Lichess puzzle id
  fen        text     not null,           -- position BEFORE the opponent's first move
  moves      text[]   not null,           -- full line in UCI; moves[1] is the opponent's setup move
  accept     jsonb    not null,           -- {"2":["e2e4"],"4":["d1h5","d1f7"]}: accepted moves per player ply
  rating     int      not null,
  themes     text,
  game_url   text,
  primary key (day, idx)
);
alter table public.daily_puzzles add column if not exists game_url text;
create unique index if not exists daily_puzzles_puzzle_id on public.daily_puzzles (puzzle_id);

create table if not exists public.attempts (
  id           uuid primary key default gen_random_uuid(),   -- secret token held by the player's browser
  day          date        not null,
  name         text        not null check (char_length(name) between 1 and 30),
  email        text        not null check (char_length(email) <= 254 and email ~* '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
  consent      boolean     not null default false,           -- ticked "send me emails" (CASL)
  ip_hash      text,
  started_at   timestamptz not null default now(),
  finished_at  timestamptz,
  cur_idx      smallint    not null default 1,               -- puzzle being played (1..10)
  cur_ply      smallint    not null default 2,               -- next player move, as an index into moves[]
  solved       smallint    not null default 0,
  results      text        not null default ''               -- '1' solved / '0' missed, per puzzle
);
create unique index if not exists attempts_one_per_email on public.attempts (day, lower(email));
create index if not exists attempts_day_ip on public.attempts (day, ip_hash);

alter table public.daily_puzzles enable row level security;
alter table public.attempts      enable row level security;
revoke all on public.daily_puzzles, public.attempts from anon, authenticated;

-- ---------- Helpers (not callable by visitors) ----------

create or replace function public.tlm_now_local() returns timestamp
language sql stable as $$ select now() at time zone 'America/Toronto' $$;

create or replace function public.tlm_today() returns date
language sql stable as $$ select public.tlm_now_local()::date $$;

create or replace function public.tlm_is_open() returns boolean
language sql stable as $$ select public.tlm_now_local()::time < time '20:00' $$;

create or replace function public.tlm_puzzle_view(p_day date, p_idx smallint)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  select jsonb_build_object(
    'idx', idx, 'total', 10, 'fen', fen, 'setup', moves[1], 'rating', rating)
  from daily_puzzles where day = p_day and idx = p_idx
$$;

create or replace function public.tlm_summary(a public.attempts)
returns jsonb language sql stable as $$
  select jsonb_build_object(
    'done', true,
    'solved', a.solved,
    'results', a.results,
    'ms', (extract(epoch from (a.finished_at - a.started_at)) * 1000)::bigint,
    'rank', (select count(*) + 1 from public.attempts b
              where b.day = a.day and b.finished_at is not null
                and (b.solved > a.solved
                     or (b.solved = a.solved and (b.finished_at - b.started_at) < (a.finished_at - a.started_at)))))
$$;

-- ---------- Visitor functions ----------

-- Start today's challenge. Returns a secret token and puzzle 1.
create or replace function public.start_challenge(p_name text, p_email text, p_consent boolean default false)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  v_day   date := tlm_today();
  v_ip    text := coalesce(split_part(current_setting('request.headers', true)::json->>'x-forwarded-for', ',', 1), '');
  v_hash  text;
  v_id    uuid;
begin
  if not tlm_is_open() then
    return jsonb_build_object('error', 'closed');
  end if;
  if (select count(*) from daily_puzzles where day = v_day) < 10 then
    return jsonb_build_object('error', 'not_ready');
  end if;

  p_name  := btrim(coalesce(p_name, ''));
  p_email := lower(btrim(coalesce(p_email, '')));
  if char_length(p_name) not between 1 and 30 then
    return jsonb_build_object('error', 'bad_name');
  end if;
  if char_length(p_email) > 254 or p_email !~* '^[^@\s]+@[^@\s]+\.[^@\s]+$' then
    return jsonb_build_object('error', 'bad_email');
  end if;

  if v_ip <> '' then
    v_hash := encode(digest(v_ip || v_day::text, 'sha256'), 'hex');
    if (select count(*) from attempts where day = v_day and ip_hash = v_hash) >= 3 then
      return jsonb_build_object('error', 'too_many');
    end if;
  end if;

  begin
    insert into attempts (day, name, email, consent, ip_hash)
    values (v_day, p_name, p_email, coalesce(p_consent, false), v_hash)
    returning id into v_id;
  exception when unique_violation then
    return jsonb_build_object('error', 'already_played');
  end;

  return jsonb_build_object('token', v_id, 'puzzle', tlm_puzzle_view(v_day, 1::smallint));
end $$;

-- Play one move (UCI, e.g. "e2e4" or "e7e8q").
create or replace function public.play_move(p_token uuid, p_move text)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  a     attempts;
  p     daily_puzzles;
  v_len int;
  v_ok  boolean;
  v_res jsonb;
begin
  select * into a from attempts where id = p_token for update;
  if not found then return jsonb_build_object('error', 'no_attempt'); end if;
  if a.finished_at is not null then return tlm_summary(a); end if;
  if a.day <> tlm_today() or not tlm_is_open() then
    return jsonb_build_object('error', 'closed');
  end if;
  if p_move !~ '^[a-h][1-8][a-h][1-8][qrbn]?$' then
    return jsonb_build_object('error', 'bad_move');
  end if;

  select * into p from daily_puzzles where day = a.day and idx = a.cur_idx;
  v_len := array_length(p.moves, 1);
  v_ok  := coalesce(p.accept -> a.cur_ply::text, '[]'::jsonb) ? p_move;

  if v_ok and a.cur_ply < v_len then
    -- correct, puzzle continues: the opponent replies
    update attempts set cur_ply = a.cur_ply + 2 where id = a.id;
    return jsonb_build_object('result', 'correct', 'reply', p.moves[a.cur_ply + 1]);
  end if;

  -- puzzle over: solved (v_ok on last move) or missed (wrong move)
  a.results := a.results || case when v_ok then '1' else '0' end;
  a.solved  := a.solved + case when v_ok then 1 else 0 end;

  if a.cur_idx >= 10 then
    update attempts set results = a.results, solved = a.solved, finished_at = now()
      where id = a.id returning * into a;
    return jsonb_build_object('result', case when v_ok then 'solved' else 'wrong' end) || tlm_summary(a);
  end if;

  update attempts set results = a.results, solved = a.solved, cur_idx = a.cur_idx + 1, cur_ply = 2
    where id = a.id;
  return jsonb_build_object(
    'result', case when v_ok then 'solved' else 'wrong' end,
    'next', tlm_puzzle_view(a.day, (a.cur_idx + 1)::smallint));
end $$;

-- Resume after a page reload.
create or replace function public.get_state(p_token uuid)
returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare
  a attempts;
  p daily_puzzles;
begin
  select * into a from attempts where id = p_token;
  if not found then return jsonb_build_object('error', 'no_attempt'); end if;
  if a.finished_at is not null then return tlm_summary(a); end if;
  if a.day <> tlm_today() or not tlm_is_open() then return jsonb_build_object('error', 'closed'); end if;
  select * into p from daily_puzzles where day = a.day and idx = a.cur_idx;
  return jsonb_build_object(
    'puzzle', tlm_puzzle_view(a.day, a.cur_idx),
    'played', to_jsonb(p.moves[2 : a.cur_ply - 1]),   -- moves already made in this puzzle
    'solved', a.solved,
    'results', a.results,
    'started_at', a.started_at);
end $$;

-- Leaderboard. Anyone can see whether today's challenge is open and how many
-- are playing, but the top list (first names only) is shown only to players
-- who entered their email and started today's challenge (valid token).
drop function if exists public.leaderboard(date);
create or replace function public.leaderboard(p_token uuid default null)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  with d as (select tlm_today() as day),
  me as (select exists (select 1 from attempts a, d where a.id = p_token and a.day = d.day) as ok),
  ranked as (
    select split_part(a.name, ' ', 1) as name, a.solved,
           (extract(epoch from (a.finished_at - a.started_at)) * 1000)::bigint as ms
    from attempts a, d
    where a.day = d.day and a.finished_at is not null
    order by a.solved desc, (a.finished_at - a.started_at) asc
    limit 20)
  select jsonb_build_object(
    'day', (select day from d),
    'open', tlm_is_open(),
    'players', (select count(*) from attempts a, d where a.day = d.day),
    'ready', (select count(*) from daily_puzzles p, d where p.day = d.day) = 10,
    'unlocked', (select ok from me),
    'top', case when (select ok from me)
                then coalesce((select jsonb_agg(to_jsonb(ranked)) from ranked), '[]'::jsonb)
                else null end)
$$;

-- For the daily winner email (GitHub Action, service key only).
create or replace function public.daily_winner(p_day date)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  select jsonb_build_object(
    'day', p_day,
    'players', (select count(*) from attempts where day = p_day),
    'finished', (select count(*) from attempts where day = p_day and finished_at is not null),
    'opted_in', (select count(*) from attempts where day = p_day and consent),
    'tomorrow_ready', (select count(*) from daily_puzzles where day = p_day + 1) = 10,
    'perfect', coalesce((select jsonb_agg(w) from (
        select name, email,
               (extract(epoch from (finished_at - started_at)) * 1000)::bigint as ms,
               (finished_at - started_at) < interval '30 seconds' as suspicious
        from attempts
        where day = p_day and finished_at is not null and solved = 10
        order by (finished_at - started_at) asc
        limit 5) w), '[]'::jsonb))
$$;

-- ---------- Permissions ----------

revoke execute on all functions in schema public from public, anon, authenticated;
grant  execute on function public.start_challenge(text, text, boolean) to anon, authenticated;
grant  execute on function public.play_move(uuid, text)                 to anon, authenticated;
grant  execute on function public.get_state(uuid)                       to anon, authenticated;
grant  execute on function public.leaderboard(uuid)                     to anon, authenticated;

-- The GitHub Actions use the service key (role service_role).
do $$ begin
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.daily_winner(date) to service_role;
  end if;
end $$;
