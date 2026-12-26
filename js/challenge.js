// Think Like Me — Daily Challenge (talks to the Supabase functions in supabase/schema.sql)
import { Chess } from './vendor/chess.js';

const cfg = window.TLM_CONFIG || {};
const API = (cfg.supabaseUrl || '').replace(/\/$/, '');
const KEY = cfg.supabaseAnonKey || '';
const $ = id => document.getElementById(id);
const FILES = 'abcdefgh';

const MESSAGES = {
  closed: "Today's challenge is closed. It runs 12 AM – 8 PM Eastern. A new one opens at midnight.",
  already_played: 'This email has already played today. Come back tomorrow!',
  too_many: 'Too many attempts from this connection today. Come back tomorrow!',
  not_ready: "Today's puzzles are on their way. Check back in a little while.",
  bad_name: 'Please enter a first name (up to 30 letters).',
  bad_email: 'Please enter a valid email address.',
  no_attempt: 'We could not find your game. Refresh the page to start again.',
  bad_move: 'That move could not be sent. Try again.',
};

// ---------- API ----------
async function rpc(fn, args = {}) {
  const res = await fetch(`${API}/rest/v1/rpc/${fn}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', apikey: KEY, Authorization: `Bearer ${KEY}` },
    body: JSON.stringify(args),
  });
  if (!res.ok) throw new Error(`${fn} failed (${res.status})`);
  return res.json();
}

// ---------- State ----------
const S = {
  day: null, token: null, chess: null, player: 'w',
  selected: null, last: null, busy: true,
  results: '', idx: 1, startedAt: null, timer: null,
};

function status(msg, kind = '') {
  const el = $('status');
  el.hidden = !msg;
  el.textContent = msg || '';
  el.className = `card status ${kind}`;
}

const fmt = ms => {
  const s = Math.max(0, Math.round(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
};

// ---------- Board ----------
function squareName(file, rank) { return FILES[file] + (rank + 1); }

function renderBoard() {
  const board = $('board');
  const legal = S.selected
    ? S.chess.moves({ square: S.selected, verbose: true }).map(m => m.to)
    : [];
  const cells = [];
  for (let r = 7; r >= 0; r--) {
    for (let f = 0; f < 8; f++) {
      const file = S.player === 'w' ? f : 7 - f;
      const rank = S.player === 'w' ? r : 7 - r;
      const sq = squareName(file, rank);
      const piece = S.chess.get(sq);
      const cls = ['sq', (file + rank) % 2 ? 'light' : 'dark'];
      if (S.last && (S.last[0] === sq || S.last[1] === sq)) cls.push('last');
      if (S.selected === sq) cls.push('sel');
      if (legal.includes(sq)) cls.push(piece ? 'cap' : 'dot');
      const img = piece ? `<img src="assets/pieces/${piece.color}${piece.type.toUpperCase()}.svg" alt="" draggable="false">` : '';
      const coordF = (r === 0 || (S.player === 'b' && r === 0)) ? `<span class="cf">${FILES[file]}</span>` : '';
      const coordR = f === 0 ? `<span class="cr">${rank + 1}</span>` : '';
      cells.push(`<div class="${cls.join(' ')}" data-sq="${sq}">${img}${coordF}${coordR}</div>`);
    }
  }
  board.innerHTML = cells.join('');
}

function onBoardClick(e) {
  const cell = e.target.closest('.sq');
  if (!cell || S.busy) return;
  const sq = cell.dataset.sq;
  const piece = S.chess.get(sq);

  if (S.selected) {
    const move = S.chess.moves({ square: S.selected, verbose: true }).find(m => m.to === sq);
    if (move) {
      if (move.flags.includes('p')) return askPromotion(S.selected, sq);
      return playMove(S.selected, sq);
    }
  }
  S.selected = piece && piece.color === S.player ? sq : null;
  renderBoard();
}

function askPromotion(from, to) {
  const box = $('promo');
  box.innerHTML = ['q', 'r', 'b', 'n'].map(p =>
    `<button type="button" data-p="${p}"><img src="assets/pieces/${S.player}${p.toUpperCase()}.svg" alt="${p}"></button>`).join('');
  box.hidden = false;
  box.onclick = ev => {
    const b = ev.target.closest('button');
    if (!b) return;
    box.hidden = true;
    playMove(from, to, b.dataset.p);
  };
}

function applyUci(uci) {
  const m = S.chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
  S.last = [m.from, m.to];
}

function flash(kind) {
  const b = $('board');
  b.classList.remove('good', 'bad');
  void b.offsetWidth;
  b.classList.add(kind);
}

function renderDots() {
  const out = [];
  for (let i = 1; i <= 10; i++) {
    const r = S.results[i - 1];
    const cls = r === '1' ? 'ok' : r === '0' ? 'miss' : i === S.idx ? 'now' : '';
    out.push(`<i class="${cls}"></i>`);
  }
  $('dots').innerHTML = out.join('');
  $('pnum').textContent = `Puzzle ${S.idx} / 10`;
}

// ---------- Game flow ----------
function loadPuzzle(p, played = []) {
  S.idx = p.idx;
  S.chess = new Chess(p.fen);
  S.player = S.chess.turn() === 'w' ? 'b' : 'w';   // the setup move is the opponent's
  S.selected = null;
  S.last = null;
  S.busy = true;
  renderDots();
  $('hint').textContent = `Find the best move for ${S.player === 'w' ? 'White' : 'Black'}.`;
  renderBoard();
  const go = () => {
    applyUci(p.setup);
    played.forEach(applyUci);
    renderBoard();
    S.busy = false;
  };
  if (played.length) go(); else setTimeout(go, 600);
}

async function playMove(from, to, promotion) {
  S.busy = true;
  S.selected = null;
  const uci = from + to + (promotion || '');
  applyUci(uci);
  renderBoard();

  let res;
  try {
    res = await rpc('play_move', { p_token: S.token, p_move: uci });
  } catch (err) {
    S.chess.undo(); S.last = null; renderBoard(); S.busy = false;
    $('hint').textContent = 'Connection problem. Try your move again.';
    return;
  }
  if (res.error) { stopClock(); status(MESSAGES[res.error] || res.error, 'warn'); return; }

  if (res.result === 'correct') {
    $('hint').textContent = 'Correct! Keep going…';
    setTimeout(() => { applyUci(res.reply); renderBoard(); S.busy = false; }, 350);
    return;
  }

  const solved = res.result === 'solved';
  S.results += solved ? '1' : '0';
  flash(solved ? 'good' : 'bad');
  $('hint').textContent = solved ? 'Solved!' : 'Not the move. On to the next puzzle.';
  renderDots();
  setTimeout(() => {
    if (res.done) finish(res);
    else loadPuzzle(res.next);
  }, 900);
}

function startClock(startedAt) {
  S.startedAt = startedAt;
  clearInterval(S.timer);
  const tick = () => { $('clock').textContent = fmt(Date.now() - S.startedAt); };
  tick();
  S.timer = setInterval(tick, 500);
}
function stopClock() { clearInterval(S.timer); }

function startGame(state) {
  status('');
  $('start').hidden = true;
  $('done').hidden = true;
  $('game').hidden = false;
  S.results = state.results || '';
  startClock(state.started_at ? Date.parse(state.started_at) : Date.now());
  refreshBoard();
  loadPuzzle(state.puzzle, state.played || []);
}

function finish(sum) {
  stopClock();
  $('game').hidden = true;
  $('start').hidden = true;
  $('done').hidden = false;
  const perfect = sum.solved === 10;
  $('done-title').textContent = perfect ? 'Perfect score!' : 'Finished!';
  $('done-line').textContent = `${sum.solved} / 10 solved in ${fmt(sum.ms)}`;
  $('done-rank').textContent = `You're #${sum.rank} today so far.` +
    (perfect ? ' If you are still the fastest at 8 PM Eastern, the 50% coupon comes to your email.' : '');
  const squares = (sum.results || '').split('').map(c => (c === '1' ? '🟩' : '🟥')).join('');
  $('share').onclick = async () => {
    const text = `Think Like Me Daily Challenge ${S.day}: ${sum.solved}/10 in ${fmt(sum.ms)}\n${squares}\n${location.href}`;
    try { await navigator.clipboard.writeText(text); $('share').textContent = 'Copied!'; }
    catch { $('share').textContent = text; }
  };
  refreshBoard();
}

// ---------- Leaderboard ----------
async function refreshBoard() {
  try {
    const lb = await rpc('leaderboard', { p_token: S.token || null });
    $('lb-meta').textContent = `${lb.players} player${lb.players === 1 ? '' : 's'} today · ${lb.open ? 'open until 8 PM Eastern' : 'closed'}`;
    if (!lb.unlocked) {
      $('lb').innerHTML = '<li class="empty locked">🔒 Enter your email and start today\'s challenge to see the leaderboard.</li>';
    } else {
      $('lb').innerHTML = lb.top.length
        ? lb.top.map(r => `<li><span>${escapeHtml(r.name)}</span><b>${r.solved}/10 · ${fmt(r.ms)}</b></li>`).join('')
        : '<li class="empty">No finishers yet. Be the first!</li>';
    }
    return lb;
  } catch { return null; }
}
const escapeHtml = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ---------- Start ----------
async function init() {
  $('board').addEventListener('click', onBoardClick);

  if (!API || !KEY) {
    status('The Daily Challenge is being set up. Check back soon!', 'warn');
    return;
  }

  const day = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Toronto', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  S.token = localStorage.getItem(`tlm-attempt-${day}`) || null;
  const lb = await refreshBoard();
  if (!lb) { status('Could not load the challenge. Please refresh the page.', 'warn'); return; }
  S.day = lb.day;
  setInterval(refreshBoard, 30000);

  if (S.token) {
    try {
      const st = await rpc('get_state', { p_token: S.token });
      if (st.done) return finish(st);
      if (st.puzzle) return startGame(st);
    } catch { /* fall through */ }
    localStorage.removeItem(`tlm-attempt-${S.day}`);
    S.token = null;
  }

  if (!lb.open) return status(MESSAGES.closed);
  if (!lb.ready) return status(MESSAGES.not_ready);
  status('');
  $('start').hidden = false;
}

$('start').addEventListener('submit', async e => {
  e.preventDefault();
  const f = e.target;
  const btn = f.querySelector('button');
  btn.disabled = true;
  try {
    const res = await rpc('start_challenge', {
      p_name: f.name.value, p_email: f.email.value, p_consent: f.consent.checked,
    });
    if (res.error) { status(MESSAGES[res.error] || res.error, 'warn'); btn.disabled = false; return; }
    S.token = res.token;
    localStorage.setItem(`tlm-attempt-${S.day}`, res.token);
    startGame({ puzzle: res.puzzle, played: [], results: '' });
  } catch {
    status('Connection problem. Please try again.', 'warn');
    btn.disabled = false;
  }
});

init();
