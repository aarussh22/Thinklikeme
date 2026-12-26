// Small click-to-move chessboard used by Puzzle Rush.
import { Chess } from './vendor/chess.js';

const FILES = 'abcdefgh';

export class Board {
  constructor(el, { onMove, promoEl } = {}) {
    this.el = el;
    this.promoEl = promoEl;
    this.onMove = onMove || (() => {});
    this.chess = new Chess();
    this.player = 'w';
    this.selected = null;
    this.last = null;
    this.locked = true;
    el.addEventListener('click', e => this.click(e));
  }

  load(fen) {
    this.chess = new Chess(fen);
    this.player = this.chess.turn() === 'w' ? 'b' : 'w';   // first move is the opponent's
    this.selected = null;
    this.last = null;
    this.render();
  }

  apply(uci) {
    const m = this.chess.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    this.last = [m.from, m.to];
    this.render();
    return m;
  }

  undo() { this.chess.undo(); this.last = null; this.render(); }

  flash(kind) {
    this.el.classList.remove('good', 'bad');
    void this.el.offsetWidth;
    this.el.classList.add(kind);
  }

  render() {
    const legal = this.selected ? this.chess.moves({ square: this.selected, verbose: true }).map(m => m.to) : [];
    const cells = [];
    for (let r = 7; r >= 0; r--) {
      for (let f = 0; f < 8; f++) {
        const file = this.player === 'w' ? f : 7 - f;
        const rank = this.player === 'w' ? r : 7 - r;
        const sq = FILES[file] + (rank + 1);
        const piece = this.chess.get(sq);
        const cls = ['sq', (file + rank) % 2 ? 'light' : 'dark'];
        if (this.last && this.last.includes(sq)) cls.push('last');
        if (this.selected === sq) cls.push('sel');
        if (legal.includes(sq)) cls.push(piece ? 'cap' : 'dot');
        const img = piece ? `<img src="assets/pieces/${piece.color}${piece.type.toUpperCase()}.svg" alt="" draggable="false">` : '';
        const cf = r === 0 ? `<span class="cf">${FILES[file]}</span>` : '';
        const cr = f === 0 ? `<span class="cr">${rank + 1}</span>` : '';
        cells.push(`<div class="${cls.join(' ')}" data-sq="${sq}">${img}${cf}${cr}</div>`);
      }
    }
    this.el.innerHTML = cells.join('');
  }

  click(e) {
    const cell = e.target.closest('.sq');
    if (!cell || this.locked) return;
    const sq = cell.dataset.sq;
    const piece = this.chess.get(sq);
    if (this.selected) {
      const move = this.chess.moves({ square: this.selected, verbose: true }).find(m => m.to === sq);
      if (move) {
        const from = this.selected;
        this.selected = null;
        if (move.flags.includes('p')) return this.askPromotion(from, sq);
        return this.onMove(from + sq);
      }
    }
    this.selected = piece && piece.color === this.player ? sq : null;
    this.render();
  }

  askPromotion(from, to) {
    const box = this.promoEl;
    if (!box) return this.onMove(from + to + 'q');
    box.innerHTML = ['q', 'r', 'b', 'n'].map(p =>
      `<button type="button" data-p="${p}"><img src="assets/pieces/${this.player}${p.toUpperCase()}.svg" alt="${p}"></button>`).join('');
    box.hidden = false;
    box.onclick = ev => {
      const b = ev.target.closest('button');
      if (!b) return;
      box.hidden = true;
      this.onMove(from + to + b.dataset.p);
    };
  }
}
