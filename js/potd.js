// Think Like Me — Puzzle of the Day. Everyone gets the same puzzle each day
// (Toronto date), picked from puzzles/rush.json. Easier early in the week,
// harder on the weekend. Unlimited tries; your daily streak is saved on this device.
import { Board } from './board.js';
import { enabled, rpc, session } from './api.js';

const el = document.getElementById('potd');
if (el) init(el);

function torontoDate() {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Toronto', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
}
function hash(s) { let h = 2166136261; for (const c of s) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
};

async function init(root) {
  root.innerHTML = `
    <div class="potd-head"><span id="potd-title">Loading today's puzzle…</span><span id="potd-streak" class="potd-streak"></span></div>
    <div class="board-wrap"><div id="potd-board" class="board" aria-label="Puzzle of the day board"></div><div id="potd-promo" class="promo" hidden></div></div>
    <p id="potd-msg" class="potd-msg"></p>
    <div class="potd-actions">
      <button type="button" id="potd-hint">Hint</button>
      <button type="button" id="potd-solution">Show solution</button>
      <button type="button" id="potd-retry">Try again</button>
    </div>`;
  const $ = id => document.getElementById(id);

  let levels;
  try {
    const res = await fetch('puzzles/rush.json');
    levels = (await res.json()).levels.filter(l => l.p.length);
  } catch {
    root.innerHTML = '<p class="potd-msg">Today\'s puzzle is on its way. Check back soon!</p>';
    return;
  }

  const day = torontoDate();
  const weekday = new Date(`${day}T12:00:00`).getDay();          // 0 = Sunday
  const target = [1500, 900, 1000, 1100, 1250, 1350, 1450][weekday];
  const level = levels.reduce((a, b) => (Math.abs(b.rating - target) < Math.abs(a.rating - target) ? b : a));
  const [fen, line, accept] = level.p[hash(day) % level.p.length];
  const moves = line.split(' ');

  const nice = new Date(`${day}T12:00:00`).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  $('potd-title').innerHTML = `<b>Puzzle of the Day</b> · ${nice} · ~${level.rating}`;

  let ply = 2, mistakes = 0, done = false, sawSolution = false;
  const board = new Board($('potd-board'), { onMove: uci => move(uci), promoEl: $('potd-promo') });
  const msg = (t, cls = '') => { $('potd-msg').textContent = t; $('potd-msg').className = `potd-msg ${cls}`; };

  let serverStreak = null;   // registered players: streak follows them across devices
  function showStreak() {
    const n = serverStreak ?? Number(store.get('tlm-potd-streak') || 0);
    $('potd-streak').textContent = n > 0 ? `🔥 ${n}-day streak` : '';
  }
  if (enabled && await session()) {
    rpc('my_profile').then(p => { if (p.registered) { serverStreak = p.potd_streak; showStreak(); } }).catch(() => {});
  }

  function reset() {
    ply = 2; done = false;
    board.locked = true;
    board.load(fen);
    msg(`Find the best move for ${board.player === 'w' ? 'White' : 'Black'}.`);
    $('potd-hint').disabled = false;
    setTimeout(() => { board.apply(moves[0]); board.locked = false; }, 500);
  }

  function solved() {
    done = true;
    board.locked = true;
    board.flash('good');
    $('potd-hint').disabled = true;
    if (store.get('tlm-potd-last') !== day) {
      const yesterday = new Date(`${day}T12:00:00`); yesterday.setDate(yesterday.getDate() - 1);
      const y = yesterday.toISOString().slice(0, 10);
      if (!sawSolution) {
        const streak = store.get('tlm-potd-last') === y ? Number(store.get('tlm-potd-streak') || 0) + 1 : 1;
        store.set('tlm-potd-streak', String(streak));
        store.set('tlm-potd-last', day);
      }
    }
    if (enabled && !sawSolution && serverStreak !== null) {
      rpc('potd_solved').then(r => { if (r.potd_streak) { serverStreak = r.potd_streak; showStreak(); } }).catch(() => {});
    }
    showStreak();
    msg(mistakes === 0 ? 'Solved first try! New puzzle tomorrow.' : 'Solved! New puzzle tomorrow.', 'ok');
  }

  function move(uci) {
    if (done) return;
    board.locked = true;
    const ok = (accept[String(ply)] || []).includes(uci);
    board.apply(uci);
    if (!ok) {
      mistakes += 1;
      board.flash('bad');
      msg('Not quite. Try again!', 'no');
      setTimeout(() => { board.undo(); board.last = null; board.render(); board.locked = false; }, 600);
      return;
    }
    if (ply >= moves.length) return solved();
    const reply = moves[ply];
    ply += 2;
    msg('Good move! Keep going…');
    setTimeout(() => { board.apply(reply); board.locked = false; }, 350);
  }

  $('potd-hint').addEventListener('click', () => {
    if (done || board.locked) return;
    const from = moves[ply - 1].slice(0, 2);
    mistakes += 1;   // a hint means it's no longer "first try"
    const cell = $('potd-board').querySelector(`[data-sq="${from}"]`);
    if (cell) cell.classList.add('hint');
    msg('Hint: move the highlighted piece.');
  });

  $('potd-solution').addEventListener('click', () => {
    if (done) return;
    mistakes += 1;
    sawSolution = true;
    board.locked = true;
    done = true;
    const rest = moves.slice(ply - 1);
    let i = 0;
    const step = () => {
      if (i >= rest.length) { msg('That was the solution. Try again tomorrow!'); return; }
      board.apply(rest[i++]);
      setTimeout(step, 700);
    };
    step();
  });

  $('potd-retry').addEventListener('click', reset);

  showStreak();
  reset();
}
