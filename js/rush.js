// Think Like Me — Puzzle Rush.
// Practice: free, puzzles from puzzles/rush.json, checked in the browser.
// Ranked: registered players; puzzles, answers and the clock live in the database.
import { Board } from './board.js';
import { enabled, rpc } from './api.js';
import { mountAccount } from './account.js';

const $ = id => document.getElementById(id);
const LIVES = 3;
const MODE_NAME = { 3: '3 minutes', 5: '5 minutes', 0: 'Survival' };
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const G = {
  levels: null, mode: 3, ranked: false, run: null, score: 0, misses: 0, level: 0, used: new Set(),
  puzzle: null, moves: [], ply: 2, rating: 0, endAt: 0, timer: null, over: true, trail: [],
};
let profile = { signed_in: false };
let boardMode = 3;
let account = null;

const board = new Board($('board'), { onMove: uci => (G.ranked ? rankedMove(uci) : practiceMove(uci)), promoEl: $('promo') });

const fmt = ms => {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};
const best = mode => { try { return Number(localStorage.getItem(`tlm-rush-best-${mode}`) || 0); } catch { return 0; } };
const setBest = (mode, v) => { try { localStorage.setItem(`tlm-rush-best-${mode}`, String(v)); } catch { /* private mode */ } };

function show(id) { for (const s of ['menu', 'game', 'done']) $(s).hidden = s !== id; }
function status(msg) { $('status').hidden = !msg; $('status').textContent = msg || ''; }

function renderMenu() {
  for (const m of [3, 5, 0]) {
    const b = best(m);
    $(`best-${m}`).textContent = b ? `Your best: ${b}` : '';
  }
  show('menu');
  $('account').hidden = !enabled;
  refreshRanked();
}

function renderHud() {
  $('score').textContent = G.score;
  $('strikes').innerHTML = Array.from({ length: LIVES }, (_, i) =>
    `<i class="${i < G.misses ? 'x' : ''}">${i < G.misses ? '✕' : '♥'}</i>`).join('');
  $('trail').innerHTML = G.trail.slice(-40).map(ok => `<i class="${ok ? 'ok' : 'miss'}"></i>`).join('');
  $('level').innerHTML = (G.rating ? `~${G.rating}` : '') + (G.ranked ? '<span class="ranked-tag">RANKED</span>' : '');
}

function startClock(ms, onEnd) {
  clearInterval(G.timer);
  G.endAt = Date.now() + ms;
  const tick = () => {
    const left = G.endAt - Date.now();
    $('clock').textContent = fmt(left);
    $('clock').classList.toggle('low', left < 15000);
    if (left <= 0) { clearInterval(G.timer); onEnd(); }
  };
  tick();
  G.timer = setInterval(tick, 250);
}

function resetRun(mode, ranked) {
  Object.assign(G, { mode, ranked, score: 0, misses: 0, level: 0, used: new Set(), trail: [], over: false, rating: 0 });
  show('game');
  $('clock').hidden = !mode;
  renderHud();
}

function loadPosition(fen, setup) {
  G.ply = 2;
  board.locked = true;
  board.load(fen);
  $('hint').textContent = `Find the best move for ${board.player === 'w' ? 'White' : 'Black'}.`;
  renderHud();
  setTimeout(() => { if (!G.over) { board.apply(setup); board.locked = false; } }, 350);
}

function markPuzzle(solved) {
  G.trail.push(solved);
  board.flash(solved ? 'good' : 'bad');
  $('hint').textContent = solved ? 'Solved!' : 'Not the move.';
}

// ---------- Practice (in the browser) ----------
function startPractice(mode) {
  resetRun(mode, false);
  if (mode) startClock(mode * 60000, () => finishPractice("Time's up!"));
  else clearInterval(G.timer);
  nextPractice();
}

function pick() {
  const lvIdx = Math.min(G.level, G.levels.length - 1);
  const lv = G.levels[lvIdx];
  const fresh = lv.p.map((_, i) => i).filter(i => !G.used.has(`${lvIdx}:${i}`));
  const pool = fresh.length ? fresh : lv.p.map((_, i) => i);
  const i = pool[Math.floor(Math.random() * pool.length)];
  G.used.add(`${lvIdx}:${i}`);
  G.rating = lv.rating;
  return lv.p[i];
}

function nextPractice() {
  if (G.over) return;
  const [fen, line, accept] = pick();
  G.puzzle = { accept };
  G.moves = line.split(' ');
  loadPosition(fen, G.moves[0]);
}

function practiceMove(uci) {
  if (G.over) return;
  board.locked = true;
  const ok = (G.puzzle.accept[String(G.ply)] || []).includes(uci);
  board.apply(uci);
  if (ok && G.ply < G.moves.length) {
    const reply = G.moves[G.ply];
    G.ply += 2;
    $('hint').textContent = 'Correct! Keep going…';
    setTimeout(() => { if (!G.over) { board.apply(reply); board.locked = false; } }, 250);
    return;
  }
  markPuzzle(ok);
  if (ok) G.score += 1; else G.misses += 1;
  G.level += 1;
  renderHud();
  if (G.misses >= LIVES) return setTimeout(() => finishPractice('3 mistakes. Run over!'), 500);
  setTimeout(nextPractice, ok ? 350 : 700);
}

function finishPractice(title) {
  if (G.over) return;
  G.over = true;
  clearInterval(G.timer);
  board.locked = true;
  const prev = best(G.mode);
  const record = G.score > prev;
  if (record) setBest(G.mode, G.score);
  $('done-title').textContent = record && G.score > 0 ? 'New personal best!' : title;
  $('done-score').textContent = G.score;
  $('done-best').textContent = `Practice · ${MODE_NAME[G.mode]} · your best: ${Math.max(prev, G.score)}`;
  $('done-rank').textContent = profile.registered ? '' : 'Register for free to play Ranked and win a free lesson every week.';
  $('share').textContent = 'Copy my score';
  show('done');
}

// ---------- Ranked (checked by the database) ----------
const RANKED_ERRORS = {
  not_registered: 'Register (free) to play Ranked Puzzle Rush.',
  daily_limit: "You've played 10 ranked runs today. Practice is unlimited, and ranked opens again tomorrow!",
  not_ready: 'Ranked puzzles are being prepared. Try Practice for now!',
};

async function startRanked(mode) {
  if (!profile.registered) {
    $('account').hidden = false;
    $('account').scrollIntoView({ behavior: 'smooth', block: 'center' });
    return;
  }
  status('');
  let res;
  try { res = await rpc('start_rush', { p_mode: mode }); }
  catch { status('Connection problem. Please try again.'); return; }
  if (res.error) { status(RANKED_ERRORS[res.error] || res.error); return; }
  resetRun(mode, true);
  G.run = res.run;
  startClock(res.ms_left, endRanked);
  G.rating = res.puzzle.rating;
  loadPosition(res.puzzle.fen, res.puzzle.setup);
}

async function rankedMove(uci) {
  if (G.over) return;
  board.locked = true;
  board.apply(uci);
  let res;
  try { res = await rpc('rush_move', { p_run: G.run, p_move: uci }); }
  catch { board.undo(); board.locked = false; $('hint').textContent = 'Connection problem. Try your move again.'; return; }
  if (res.error) { status(res.error); return endRanked(); }
  if (res.result === 'correct') {
    $('hint').textContent = 'Correct! Keep going…';
    setTimeout(() => { if (!G.over) { board.apply(res.reply); board.locked = false; } }, 200);
    return;
  }
  if (res.result === 'time') return finishRanked(res);
  const ok = res.result === 'solved';
  markPuzzle(ok);
  if (res.done) {
    G.score = res.score; G.misses = ok ? G.misses : G.misses + 1;
    renderHud();
    return setTimeout(() => finishRanked(res, '3 mistakes. Run over!'), 500);
  }
  G.score = res.score; G.misses = res.misses; G.rating = res.rating;
  renderHud();
  setTimeout(() => { if (!G.over) loadPosition(res.next.fen, res.next.setup); }, ok ? 300 : 650);
}

async function endRanked() {
  if (G.over) return;
  try { finishRanked(await rpc('rush_end', { p_run: G.run }), "Time's up!"); }
  catch { finishRanked({ score: G.score, best: G.score, rank: null }, "Time's up!"); }
}

function finishRanked(sum, title = "Time's up!") {
  if (G.over) return;
  G.over = true;
  clearInterval(G.timer);
  board.locked = true;
  const record = sum.score > 0 && sum.score >= sum.best;
  $('done-title').textContent = record ? 'New weekly best!' : title;
  $('done-score').textContent = sum.score;
  $('done-best').textContent = `Ranked · ${MODE_NAME[G.mode]} · your best this week: ${sum.best ?? sum.score}`;
  $('done-rank').textContent = sum.rank ? `You're #${sum.rank} on this week's ${G.mode}-minute board.` +
    (G.mode === 3 && sum.rank === 1 ? ' Stay on top until Sunday night to win a free lesson!' : '') : '';
  $('share').textContent = 'Copy my score';
  show('done');
  boardMode = G.mode;
  refreshRanked();
}

// ---------- Weekly leaderboard ----------
async function refreshRanked() {
  document.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', Number(t.dataset.board) === boardMode));
  for (const m of [3, 5]) $(`rbest-${m}`).textContent = '';
  if (!enabled) {
    $('rlb-meta').textContent = 'Ranked Puzzle Rush opens soon.';
    $('rlb').innerHTML = '';
    return;
  }
  try {
    const lb = await rpc('rush_leaderboard', { p_mode: boardMode });
    $('rlb-meta').textContent = `${lb.players} player${lb.players === 1 ? '' : 's'} this week`;
    if (!lb.unlocked) {
      $('rlb').innerHTML = '<li class="empty locked">🔒 Register (free) to see the leaderboard.</li>';
      return;
    }
    $('rlb').innerHTML = lb.top.length
      ? lb.top.map(r => `<li><span>${esc(r.name)}</span><b>${r.score}</b></li>`).join('')
      : '<li class="empty">No ranked runs yet this week. Be the first!</li>';
    if (lb.me) $(`rbest-${boardMode}`).textContent = `This week: ${lb.me.best} (#${lb.me.rank})`;
  } catch { /* leave as is */ }
}

// ---------- buttons ----------
document.querySelectorAll('.mode[data-mode]').forEach(b => b.addEventListener('click', () => {
  if (G.levels) { status(''); startPractice(Number(b.dataset.mode)); }
}));
document.querySelectorAll('.mode[data-ranked]').forEach(b => b.addEventListener('click', () => startRanked(Number(b.dataset.ranked))));
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => { boardMode = Number(t.dataset.board); refreshRanked(); }));
$('again').addEventListener('click', () => (G.ranked ? startRanked(G.mode) : startPractice(G.mode)));
$('menu-btn').addEventListener('click', renderMenu);
$('share').addEventListener('click', async () => {
  const squares = G.trail.map(ok => (ok ? '🟩' : '🟥')).join('');
  const kind = G.ranked ? 'Ranked ' : '';
  const text = `I solved ${G.score} puzzles in Think Like Me ${kind}Puzzle Rush (${MODE_NAME[G.mode]})!\n${squares}\n${location.href}`;
  try { await navigator.clipboard.writeText(text); $('share').textContent = 'Copied!'; }
  catch { $('share').textContent = 'Copy failed'; }
});

// ---------- start ----------
(async () => {
  renderMenu();
  if (enabled) {
    account = await mountAccount($('account'), {
      why: 'Register for free to play Ranked Puzzle Rush, appear on the leaderboards and win prizes.',
      onChange: p => {
        profile = p;
        $('account').hidden = false;
        refreshRanked();
      },
    });
  } else {
    document.querySelectorAll('.mode[data-ranked]').forEach(b => { b.disabled = true; });
  }
  try {
    const res = await fetch('puzzles/rush.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    G.levels = (data.levels || []).filter(l => l.p && l.p.length);
    if (!G.levels.length) throw new Error('empty');
  } catch {
    status('Puzzle Rush puzzles are being prepared. Check back in a few minutes!');
    document.querySelectorAll('.mode[data-mode]').forEach(b => { b.disabled = true; });
  }
})();
