// Think Like Me — Puzzle Rush. Puzzles come from puzzles/rush.json (built monthly
// from the Lichess open database by .github/workflows/rush.yml).
import { Board } from './board.js';

const $ = id => document.getElementById(id);
const LIVES = 3;
const MODE_NAME = { 3: '3 minutes', 5: '5 minutes', 0: 'Survival' };

const G = {
  levels: null, mode: 3, score: 0, misses: 0, level: 0, used: new Set(),
  puzzle: null, moves: [], ply: 2, endAt: 0, timer: null, over: true, trail: [],
};

const board = new Board($('board'), { onMove: uci => playerMove(uci), promoEl: $('promo') });

const fmt = ms => {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};
const best = mode => { try { return Number(localStorage.getItem(`tlm-rush-best-${mode}`) || 0); } catch { return 0; } };
const setBest = (mode, v) => { try { localStorage.setItem(`tlm-rush-best-${mode}`, String(v)); } catch { /* private mode */ } };

function show(id) {
  for (const s of ['menu', 'game', 'done']) $(s).hidden = s !== id;
}
function status(msg) { $('status').hidden = !msg; $('status').textContent = msg || ''; }

function renderMenu() {
  for (const m of [3, 5, 0]) {
    const b = best(m);
    $(`best-${m}`).textContent = b ? `Your best: ${b}` : '';
  }
  show('menu');
}

function renderHud() {
  $('score').textContent = G.score;
  $('strikes').innerHTML = Array.from({ length: LIVES }, (_, i) =>
    `<i class="${i < G.misses ? 'x' : ''}">${i < G.misses ? '✕' : '♥'}</i>`).join('');
  $('trail').innerHTML = G.trail.slice(-40).map(ok => `<i class="${ok ? 'ok' : 'miss'}"></i>`).join('');
  const lv = G.levels[Math.min(G.level, G.levels.length - 1)];
  $('level').textContent = lv ? `~${lv.rating}` : '';
}

// ---------- flow ----------
function start(mode) {
  G.mode = mode; G.score = 0; G.misses = 0; G.level = 0; G.used = new Set(); G.trail = []; G.over = false;
  show('game');
  clearInterval(G.timer);
  if (mode) {
    G.endAt = Date.now() + mode * 60000;
    $('clock').hidden = false;
    const tick = () => {
      const left = G.endAt - Date.now();
      $('clock').textContent = fmt(left);
      $('clock').classList.toggle('low', left < 15000);
      if (left <= 0) finish("Time's up!");
    };
    tick();
    G.timer = setInterval(tick, 250);
  } else {
    $('clock').hidden = true;
  }
  renderHud();
  nextPuzzle();
}

function pick() {
  const lv = G.levels[Math.min(G.level, G.levels.length - 1)].p;
  const fresh = lv.map((_, i) => i).filter(i => !G.used.has(`${G.level}:${i}`));
  const i = (fresh.length ? fresh : lv.map((_, k) => k))[Math.floor(Math.random() * (fresh.length || lv.length))];
  G.used.add(`${G.level}:${i}`);
  return lv[i];
}

function nextPuzzle() {
  if (G.over) return;
  const [fen, line, accept] = pick();
  G.puzzle = { fen, accept };
  G.moves = line.split(' ');
  G.ply = 2;
  board.locked = true;
  board.load(fen);
  $('hint').textContent = `Find the best move for ${board.player === 'w' ? 'White' : 'Black'}.`;
  renderHud();
  setTimeout(() => {
    if (G.over) return;
    board.apply(G.moves[0]);
    board.locked = false;
  }, 350);
}

function playerMove(uci) {
  if (G.over) return;
  board.locked = true;
  const ok = (G.puzzle.accept[String(G.ply)] || []).includes(uci);
  board.apply(uci);
  if (!ok) return endPuzzle(false);
  if (G.ply >= G.moves.length) return endPuzzle(true);
  // correct, opponent replies
  const reply = G.moves[G.ply];
  G.ply += 2;
  $('hint').textContent = 'Correct! Keep going…';
  setTimeout(() => { if (!G.over) { board.apply(reply); board.locked = false; } }, 250);
}

function endPuzzle(solved) {
  G.trail.push(solved);
  board.flash(solved ? 'good' : 'bad');
  if (solved) G.score += 1; else G.misses += 1;
  $('hint').textContent = solved ? 'Solved!' : 'Not the move.';
  G.level += 1;
  renderHud();
  if (G.misses >= LIVES) return setTimeout(() => finish('3 mistakes. Run over!'), 500);
  setTimeout(nextPuzzle, solved ? 350 : 700);
}

function finish(title) {
  if (G.over) return;
  G.over = true;
  clearInterval(G.timer);
  board.locked = true;
  const prev = best(G.mode);
  const record = G.score > prev;
  if (record) setBest(G.mode, G.score);
  $('done-title').textContent = record && G.score > 0 ? 'New personal best!' : title;
  $('done-score').textContent = G.score;
  $('done-best').textContent = `${MODE_NAME[G.mode]} · your best: ${Math.max(prev, G.score)}`;
  $('share').textContent = 'Copy my score';
  show('done');
}

// ---------- buttons ----------
document.querySelectorAll('.mode').forEach(b => b.addEventListener('click', () => {
  if (G.levels) start(Number(b.dataset.mode));
}));
$('again').addEventListener('click', () => start(G.mode));
$('menu-btn').addEventListener('click', renderMenu);
$('share').addEventListener('click', async () => {
  const squares = G.trail.map(ok => (ok ? '🟩' : '🟥')).join('');
  const text = `I solved ${G.score} puzzles in Think Like Me Puzzle Rush (${MODE_NAME[G.mode]})!\n${squares}\n${location.href}`;
  try { await navigator.clipboard.writeText(text); $('share').textContent = 'Copied!'; }
  catch { $('share').textContent = 'Copy failed'; }
});

// ---------- load puzzles ----------
(async () => {
  renderMenu();
  try {
    const res = await fetch('puzzles/rush.json', { cache: 'no-cache' });
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    G.levels = (data.levels || []).filter(l => l.p && l.p.length);
    if (!G.levels.length) throw new Error('empty');
  } catch {
    status('Puzzle Rush puzzles are being prepared. Check back in a few minutes!');
    document.querySelectorAll('.mode').forEach(b => { b.disabled = true; });
  }
})();
