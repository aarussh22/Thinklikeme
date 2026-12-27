-- =====================================================================
--  Think Like Me — puzzle database (Daily Challenge, Ranked Puzzle Rush,
--  registered players). Paste this whole file into Supabase → SQL Editor
--  → Run. Safe to re-run.
--
--  How it stays fair:
--  * Tables are locked (row level security, no policies). Visitors can
--    only call the functions at the bottom, and every function checks
--    who is signed in (Supabase email-code login).
--  * Answers never leave the database for prize games. The browser sends
--    one move at a time and only hears "correct" or "wrong".
--  * The database runs every clock.
--  * Daily Challenge: one attempt per player per day, 12 AM – 8 PM Toronto.
--  * Ranked Puzzle Rush: up to 10 runs per player per day; weekly boards.
-- =====================================================================

create extension if not exists pgcrypto;

-- ---------- Tables ----------

-- Registered players (one row per Supabase login).
create table if not exists public.players (
  id          uuid primary key,                -- = auth.uid()
  email       text not null,
  name        text not null check (char_length(name) between 1 and 30),
  consent     boolean not null default false,  -- ticked "send me emails" (CASL)
  created_at  timestamptz not null default now(),
  potd_streak int not null default 0,
  potd_last   date
);
create unique index if not exists players_email on public.players (lower(email));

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
create unique index if not exists daily_puzzles_puzzle_id on public.daily_puzzles (puzzle_id);

create table if not exists public.attempts (
  id           uuid primary key default gen_random_uuid(),   -- secret token held by the player's browser
  day          date        not null,
  player_id    uuid        not null,
  name         text        not null,
  email        text        not null,
  consent      boolean     not null default false,
  ip_hash      text,
  started_at   timestamptz not null default now(),
  finished_at  timestamptz,
  cur_idx      smallint    not null default 1,               -- puzzle being played (1..10)
  cur_ply      smallint    not null default 2,               -- next player move, as an index into moves[]
  solved       smallint    not null default 0,
  results      text        not null default ''               -- '1' solved / '0' missed, per puzzle
);
create unique index if not exists attempts_one_per_player on public.attempts (day, player_id);
create index if not exists attempts_day_ip on public.attempts (day, ip_hash);

-- Secret puzzle pool for Ranked Puzzle Rush (uploaded monthly by rush.yml).
create table if not exists public.rush_pool (
  id         serial   primary key,
  level      smallint not null,
  rating     int      not null,
  puzzle_id  text     not null unique,
  fen        text     not null,
  moves      text[]   not null,
  accept     jsonb    not null
);
create index if not exists rush_pool_level on public.rush_pool (level);

create table if not exists public.rush_runs (
  id           uuid primary key default gen_random_uuid(),
  player_id    uuid        not null,
  mode         smallint    not null check (mode in (2, 3, 5)),   -- minutes (2 since Dec 2026)
  day          date        not null,                          -- Toronto date
  week         date        not null,                          -- Monday of that week
  started_at   timestamptz not null default now(),
  ends_at      timestamptz not null,
  finished_at  timestamptz,
  score        int         not null default 0,
  misses       smallint    not null default 0,
  level        smallint    not null default 0,
  cur          jsonb,                                         -- current puzzle {fen, moves, accept}
  cur_ply      smallint    not null default 2,
  used         int[]       not null default '{}'
);
create index if not exists rush_runs_board on public.rush_runs (week, mode, score desc);
create index if not exists rush_runs_player_day on public.rush_runs (player_id, day);
alter table public.rush_runs drop constraint if exists rush_runs_mode_check;
alter table public.rush_runs add constraint rush_runs_mode_check check (mode in (2, 3, 5));

alter table public.players       enable row level security;
alter table public.daily_puzzles enable row level security;
alter table public.attempts      enable row level security;
alter table public.rush_pool     enable row level security;
alter table public.rush_runs     enable row level security;
revoke all on public.players, public.daily_puzzles, public.attempts, public.rush_pool, public.rush_runs
  from anon, authenticated;

-- ---------- Helpers (not callable by visitors) ----------

create or replace function public.tlm_now_local() returns timestamp
language sql stable as $$ select now() at time zone 'America/Toronto' $$;

create or replace function public.tlm_today() returns date
language sql stable as $$ select public.tlm_now_local()::date $$;

create or replace function public.tlm_week() returns date
language sql stable as $$ select date_trunc('week', public.tlm_now_local())::date $$;

create or replace function public.tlm_is_open() returns boolean
language sql stable as $$ select public.tlm_now_local()::time < time '20:00' $$;

-- The signed-in, registered player (null if signed out or not registered).
create or replace function public.tlm_me() returns public.players
language sql stable security definer set search_path = public, extensions as $$
  select * from players where id = auth.uid()
$$;

create or replace function public.tlm_puzzle_view(p_day date, p_idx smallint)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  select jsonb_build_object('idx', idx, 'total', 10, 'fen', fen, 'setup', moves[1], 'rating', rating)
  from daily_puzzles where day = p_day and idx = p_idx
$$;

create or replace function public.tlm_summary(a public.attempts)
returns jsonb language sql stable as $$
  select jsonb_build_object(
    'done', true, 'solved', a.solved, 'results', a.results,
    'ms', (extract(epoch from (a.finished_at - a.started_at)) * 1000)::bigint,
    'rank', (select count(*) + 1 from public.attempts b
              where b.day = a.day and b.finished_at is not null
                and (b.solved > a.solved
                     or (b.solved = a.solved and (b.finished_at - b.started_at) < (a.finished_at - a.started_at)))))
$$;

-- Pick a Ranked Rush puzzle for a level, avoiding ones already used in the run.
create or replace function public.tlm_rush_pick(p_level int, p_used int[])
returns public.rush_pool language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  lv int := least(p_level, coalesce((select max(level) from rush_pool), 0));
  r  rush_pool;
begin
  select * into r from rush_pool where level = lv and not (id = any(p_used)) order by random() limit 1;
  if not found then
    select * into r from rush_pool where level = lv order by random() limit 1;
  end if;
  return r;
end $$;

create or replace function public.tlm_rush_view(r public.rush_pool)
returns jsonb language sql immutable as $$
  select jsonb_build_object('fen', r.fen, 'setup', r.moves[1], 'rating', r.rating)
$$;

create or replace function public.tlm_rush_summary(r public.rush_runs)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  with best as (
    select player_id, max(score) as s from rush_runs
    where week = r.week and mode = r.mode and finished_at is not null group by player_id)
  select jsonb_build_object(
    'done', true, 'score', r.score, 'mode', r.mode,
    'best', coalesce((select s from best where player_id = r.player_id), r.score),
    'rank', (select count(*) + 1 from best
             where s > coalesce((select s from best b2 where b2.player_id = r.player_id), r.score)))
$$;

-- ---------- Visitor functions: account ----------

-- Who am I? Works signed out too.
create or replace function public.my_profile()
returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare
  me players := tlm_me();
  t  uuid;
begin
  if auth.uid() is null then return jsonb_build_object('signed_in', false); end if;
  if me.id is null then
    return jsonb_build_object('signed_in', true, 'registered', false, 'email', auth.jwt() ->> 'email');
  end if;
  select id into t from attempts where player_id = me.id and day = tlm_today();
  return jsonb_build_object(
    'signed_in', true, 'registered', true, 'name', me.name, 'email', me.email,
    'potd_streak', case when me.potd_last >= tlm_today() - 1 then me.potd_streak else 0 end,
    'potd_last', me.potd_last, 'today_token', t);
end $$;

-- Create or update my player profile after signing in with the email code.
create or replace function public.save_profile(p_name text, p_consent boolean default false)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  v_email text := lower(auth.jwt() ->> 'email');
begin
  if auth.uid() is null or v_email is null then return jsonb_build_object('error', 'signed_out'); end if;
  p_name := btrim(coalesce(p_name, ''));
  if char_length(p_name) not between 1 and 30 then return jsonb_build_object('error', 'bad_name'); end if;
  insert into players (id, email, name, consent) values (auth.uid(), v_email, p_name, coalesce(p_consent, false))
  on conflict (id) do update set name = excluded.name, consent = excluded.consent, email = excluded.email;
  return my_profile();
end $$;

-- Puzzle of the Day streak (just for fun; follows you across devices).
create or replace function public.potd_solved()
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  me players := tlm_me();
  d  date := tlm_today();
begin
  if me.id is null then return jsonb_build_object('error', 'not_registered'); end if;
  if me.potd_last is distinct from d then
    update players set
      potd_streak = case when potd_last = d - 1 then potd_streak + 1 else 1 end,
      potd_last = d
    where id = me.id returning * into me;
  end if;
  return jsonb_build_object('potd_streak', me.potd_streak);
end $$;

-- ---------- Visitor functions: Daily Challenge (registered players) ----------

create or replace function public.start_challenge()
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  me     players := tlm_me();
  v_day  date := tlm_today();
  v_ip   text := coalesce(split_part(current_setting('request.headers', true)::json->>'x-forwarded-for', ',', 1), '');
  v_hash text;
  a      attempts;
begin
  if me.id is null then return jsonb_build_object('error', 'not_registered'); end if;
  if not tlm_is_open() then return jsonb_build_object('error', 'closed'); end if;
  if (select count(*) from daily_puzzles where day = v_day) < 10 then
    return jsonb_build_object('error', 'not_ready');
  end if;

  -- Already started today (maybe on another device): carry on.
  select * into a from attempts where player_id = me.id and day = v_day;
  if found then
    if a.finished_at is not null then return tlm_summary(a); end if;
    return jsonb_build_object('token', a.id, 'resume', true);
  end if;

  if v_ip <> '' then
    v_hash := encode(digest(v_ip || v_day::text, 'sha256'), 'hex');
    if (select count(*) from attempts where day = v_day and ip_hash = v_hash) >= 3 then
      return jsonb_build_object('error', 'too_many');
    end if;
  end if;

  insert into attempts (day, player_id, name, email, consent, ip_hash)
  values (v_day, me.id, me.name, me.email, me.consent, v_hash)
  returning * into a;
  return jsonb_build_object('token', a.id, 'puzzle', tlm_puzzle_view(v_day, 1::smallint));
end $$;

-- Play one move (UCI, e.g. "e2e4" or "e7e8q").
create or replace function public.play_move(p_token uuid, p_move text)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  a     attempts;
  p     daily_puzzles;
  v_len int;
  v_ok  boolean;
begin
  select * into a from attempts where id = p_token and player_id = auth.uid() for update;
  if not found then return jsonb_build_object('error', 'no_attempt'); end if;
  if a.finished_at is not null then return tlm_summary(a); end if;
  if a.day <> tlm_today() or not tlm_is_open() then return jsonb_build_object('error', 'closed'); end if;
  if p_move !~ '^[a-h][1-8][a-h][1-8][qrbn]?$' then return jsonb_build_object('error', 'bad_move'); end if;

  select * into p from daily_puzzles where day = a.day and idx = a.cur_idx;
  v_len := array_length(p.moves, 1);
  v_ok  := coalesce(p.accept -> a.cur_ply::text, '[]'::jsonb) ? p_move;

  if v_ok and a.cur_ply < v_len then
    update attempts set cur_ply = a.cur_ply + 2 where id = a.id;
    return jsonb_build_object('result', 'correct', 'reply', p.moves[a.cur_ply + 1]);
  end if;

  a.results := a.results || case when v_ok then '1' else '0' end;
  a.solved  := a.solved + case when v_ok then 1 else 0 end;

  if a.cur_idx >= 10 then
    update attempts set results = a.results, solved = a.solved, finished_at = now()
      where id = a.id returning * into a;
    return jsonb_build_object('result', case when v_ok then 'solved' else 'wrong' end) || tlm_summary(a);
  end if;

  update attempts set results = a.results, solved = a.solved, cur_idx = a.cur_idx + 1, cur_ply = 2 where id = a.id;
  return jsonb_build_object('result', case when v_ok then 'solved' else 'wrong' end,
                            'next', tlm_puzzle_view(a.day, (a.cur_idx + 1)::smallint));
end $$;

-- Resume after a page reload or on another device.
create or replace function public.get_state(p_token uuid)
returns jsonb language plpgsql stable security definer set search_path = public, extensions as $$
declare
  a attempts;
  p daily_puzzles;
begin
  select * into a from attempts where id = p_token and player_id = auth.uid();
  if not found then return jsonb_build_object('error', 'no_attempt'); end if;
  if a.finished_at is not null then return tlm_summary(a); end if;
  if a.day <> tlm_today() or not tlm_is_open() then return jsonb_build_object('error', 'closed'); end if;
  select * into p from daily_puzzles where day = a.day and idx = a.cur_idx;
  return jsonb_build_object(
    'puzzle', tlm_puzzle_view(a.day, a.cur_idx),
    'played', to_jsonb(p.moves[2 : a.cur_ply - 1]),
    'solved', a.solved, 'results', a.results, 'started_at', a.started_at);
end $$;

-- Daily Challenge leaderboard. Status is public; the top list is for registered players.
drop function if exists public.leaderboard(date);
drop function if exists public.leaderboard(uuid);
create or replace function public.leaderboard()
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  with d as (select tlm_today() as day),
  ok as (select (tlm_me()).id is not null as v),
  ranked as (
    select split_part(a.name, ' ', 1) as name, a.solved,
           (extract(epoch from (a.finished_at - a.started_at)) * 1000)::bigint as ms
    from attempts a, d
    where a.day = d.day and a.finished_at is not null
    order by a.solved desc, (a.finished_at - a.started_at) asc
    limit 20)
  select jsonb_build_object(
    'day', (select day from d), 'open', tlm_is_open(),
    'players', (select count(*) from attempts a, d where a.day = d.day),
    'ready', (select count(*) from daily_puzzles p, d where p.day = d.day) = 10,
    'unlocked', (select v from ok),
    'top', case when (select v from ok)
                then coalesce((select jsonb_agg(to_jsonb(ranked)) from ranked), '[]'::jsonb) end)
$$;

-- ---------- Visitor functions: Ranked Puzzle Rush (registered players) ----------

create or replace function public.start_rush(p_mode int)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  me players := tlm_me();
  pz rush_pool;
  r  rush_runs;
begin
  if me.id is null then return jsonb_build_object('error', 'not_registered'); end if;
  if p_mode <> 2 then return jsonb_build_object('error', 'bad_mode'); end if;   -- every ranked run is 2 minutes
  if not exists (select 1 from rush_pool) then return jsonb_build_object('error', 'not_ready'); end if;
  if (select count(*) from rush_runs where player_id = me.id and day = tlm_today()) >= 10 then
    return jsonb_build_object('error', 'daily_limit');
  end if;
  -- close any unfinished run
  update rush_runs set finished_at = least(now(), ends_at) where player_id = me.id and finished_at is null;

  pz := tlm_rush_pick(0, '{}');
  insert into rush_runs (player_id, mode, day, week, ends_at, cur, used)
  values (me.id, p_mode, tlm_today(), tlm_week(), now() + make_interval(mins => p_mode),
          jsonb_build_object('fen', pz.fen, 'moves', to_jsonb(pz.moves), 'accept', pz.accept), array[pz.id])
  returning * into r;
  return jsonb_build_object('run', r.id, 'ms_left', (extract(epoch from (r.ends_at - now())) * 1000)::bigint,
                            'puzzle', tlm_rush_view(pz));
end $$;

create or replace function public.rush_move(p_run uuid, p_move text)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare
  r     rush_runs;
  pz    rush_pool;
  v_len int;
  v_ok  boolean;
  v_res text;
begin
  select * into r from rush_runs where id = p_run and player_id = auth.uid() for update;
  if not found then return jsonb_build_object('error', 'no_run'); end if;
  if r.finished_at is not null then return tlm_rush_summary(r); end if;
  if now() > r.ends_at + interval '2 seconds' then
    update rush_runs set finished_at = r.ends_at where id = r.id returning * into r;
    return jsonb_build_object('result', 'time') || tlm_rush_summary(r);
  end if;
  if p_move !~ '^[a-h][1-8][a-h][1-8][qrbn]?$' then return jsonb_build_object('error', 'bad_move'); end if;

  v_len := jsonb_array_length(r.cur -> 'moves');
  v_ok  := coalesce(r.cur -> 'accept' -> r.cur_ply::text, '[]'::jsonb) ? p_move;

  if v_ok and r.cur_ply < v_len then
    update rush_runs set cur_ply = r.cur_ply + 2 where id = r.id;
    return jsonb_build_object('result', 'correct', 'reply', r.cur -> 'moves' ->> r.cur_ply);  -- 0-based = next ply
  end if;

  v_res := case when v_ok then 'solved' else 'wrong' end;
  r.score  := r.score + case when v_ok then 1 else 0 end;
  r.misses := r.misses + case when v_ok then 0 else 1 end;
  r.level  := r.level + 1;

  if r.misses >= 3 then
    update rush_runs set score = r.score, misses = r.misses, level = r.level, finished_at = now()
      where id = r.id returning * into r;
    return jsonb_build_object('result', v_res) || tlm_rush_summary(r);
  end if;

  pz := tlm_rush_pick(r.level, r.used);
  update rush_runs set score = r.score, misses = r.misses, level = r.level, cur_ply = 2,
         cur = jsonb_build_object('fen', pz.fen, 'moves', to_jsonb(pz.moves), 'accept', pz.accept),
         used = r.used || pz.id
    where id = r.id;
  return jsonb_build_object('result', v_res, 'score', r.score, 'misses', r.misses,
                            'rating', pz.rating, 'next', tlm_rush_view(pz));
end $$;

-- Called when the clock runs out on screen.
create or replace function public.rush_end(p_run uuid)
returns jsonb language plpgsql volatile security definer set search_path = public, extensions as $$
declare r rush_runs;
begin
  select * into r from rush_runs where id = p_run and player_id = auth.uid() for update;
  if not found then return jsonb_build_object('error', 'no_run'); end if;
  if r.finished_at is null then
    update rush_runs set finished_at = least(now(), r.ends_at) where id = r.id returning * into r;
  end if;
  return tlm_rush_summary(r);
end $$;

-- This week's Ranked Rush board (best score per player). Registered players only.
create or replace function public.rush_leaderboard(p_mode int default 2)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  with me as (select (tlm_me()).id as id),
  best as (
    select r.player_id, max(r.score) as score from rush_runs r
    where r.week = tlm_week() and r.mode = p_mode and r.finished_at is not null group by r.player_id),
  top as (
    select split_part(p.name, ' ', 1) as name, b.score from best b join players p on p.id = b.player_id
    order by b.score desc, p.created_at asc limit 20)
  select jsonb_build_object(
    'week', tlm_week(), 'mode', p_mode,
    'unlocked', (select id is not null from me),
    'players', (select count(*) from best),
    'top', case when (select id is not null from me)
                then coalesce((select jsonb_agg(to_jsonb(top)) from top), '[]'::jsonb) end,
    'me', (select jsonb_build_object('best', b.score,
                                     'rank', (select count(*) + 1 from best b2 where b2.score > b.score))
           from best b, me where b.player_id = me.id))
$$;

-- ---------- For the GitHub Actions (service key only) ----------

create or replace function public.daily_winner(p_day date)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  select jsonb_build_object(
    'day', p_day,
    'players', (select count(*) from attempts where day = p_day),
    'finished', (select count(*) from attempts where day = p_day and finished_at is not null),
    'opted_in', (select count(*) from attempts where day = p_day and consent),
    'registered', (select count(*) from players),
    'tomorrow_ready', (select count(*) from daily_puzzles where day = p_day + 1) = 10,
    'perfect', coalesce((select jsonb_agg(w) from (
        select name, email, (extract(epoch from (finished_at - started_at)) * 1000)::bigint as ms,
               (finished_at - started_at) < interval '30 seconds' as suspicious
        from attempts where day = p_day and finished_at is not null and solved = 10
        order by (finished_at - started_at) asc limit 5) w), '[]'::jsonb))
$$;

-- Last week's Ranked Rush (2-minute) winner. p_week = that week's Monday.
create or replace function public.weekly_rush_winner(p_week date)
returns jsonb language sql stable security definer set search_path = public, extensions as $$
  with best as (
    select player_id, max(score) as score, count(*) as runs from rush_runs
    where week = p_week and mode = 2 and finished_at is not null group by player_id)
  select jsonb_build_object(
    'week', p_week,
    'players', (select count(*) from best),
    'top', coalesce((select jsonb_agg(w) from (
        select p.name, p.email, b.score, b.runs from best b join players p on p.id = b.player_id
        order by b.score desc, p.created_at asc limit 5) w), '[]'::jsonb))
$$;

-- Replace the whole Ranked Rush pool (rush.yml calls this monthly).
create or replace function public.replace_rush_pool(p_rows jsonb)
returns int language plpgsql volatile security definer set search_path = public, extensions as $$
begin
  delete from rush_pool where true;   -- Supabase requires a WHERE on deletes made through the API
  insert into rush_pool (level, rating, puzzle_id, fen, moves, accept)
  select (x->>'level')::smallint, (x->>'rating')::int, x->>'puzzle_id', x->>'fen',
         array(select jsonb_array_elements_text(x->'moves')), x->'accept'
  from jsonb_array_elements(p_rows) x;
  return (select count(*) from rush_pool);
end $$;

-- ---------- Permissions ----------

drop function if exists public.start_challenge(text, text, boolean);
revoke execute on all functions in schema public from public, anon, authenticated;
grant execute on function public.my_profile()                 to anon, authenticated;
grant execute on function public.save_profile(text, boolean)  to authenticated;
grant execute on function public.potd_solved()                to authenticated;
grant execute on function public.start_challenge()            to authenticated;
grant execute on function public.play_move(uuid, text)        to authenticated;
grant execute on function public.get_state(uuid)              to authenticated;
grant execute on function public.leaderboard()                to anon, authenticated;
grant execute on function public.start_rush(int)              to authenticated;
grant execute on function public.rush_move(uuid, text)        to authenticated;
grant execute on function public.rush_end(uuid)               to authenticated;
grant execute on function public.rush_leaderboard(int)        to anon, authenticated;

do $$ begin
  if exists (select 1 from pg_roles where rolname = 'service_role') then
    grant execute on function public.daily_winner(date)        to service_role;
    grant execute on function public.weekly_rush_winner(date)  to service_role;
    grant execute on function public.replace_rush_pool(jsonb)  to service_role;
  end if;
end $$;
