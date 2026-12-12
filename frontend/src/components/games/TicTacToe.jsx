import { useEffect, useRef, useState } from "react";
import { RotateCcw, X, Circle } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";

const LINES = [
  [0, 1, 2], [3, 4, 5], [6, 7, 8],
  [0, 3, 6], [1, 4, 7], [2, 5, 8],
  [0, 4, 8], [2, 4, 6],
];

const winner = (b) => {
  for (const [a, c, d] of LINES) if (b[a] && b[a] === b[c] && b[a] === b[d]) return b[a];
  return b.every(Boolean) ? "draw" : null;
};

function minimax(b, me, cur) {
  const w = winner(b);
  if (w === me) return { score: 10 };
  if (w && w !== "draw") return { score: -10 };
  if (w === "draw") return { score: 0 };
  const moves = [];
  b.forEach((v, i) => {
    if (!v) {
      const nb = b.slice(); nb[i] = cur;
      const r = minimax(nb, me, cur === "O" ? "X" : "O");
      moves.push({ i, score: r.score });
    }
  });
  return cur === me
    ? moves.reduce((a, m) => (m.score > a.score ? m : a))
    : moves.reduce((a, m) => (m.score < a.score ? m : a));
}

const cpuMove = (b, diff) => {
  const empty = b.map((v, i) => (v ? null : i)).filter((i) => i !== null);
  if (!empty.length) return null;
  if (diff === "easy") return empty[Math.floor(Math.random() * empty.length)];
  if (diff === "medium") {
    for (const p of ["O", "X"]) for (const [a, c, d] of LINES) {
      const line = [b[a], b[c], b[d]];
      if (line.filter((v) => v === p).length === 2 && line.includes("")) {
        const idx = [a, c, d][line.indexOf("")]; if (!b[idx]) return idx;
      }
    }
    return empty[Math.floor(Math.random() * empty.length)];
  }
  return minimax(b, "O", "O").i;
};

export default function TicTacToe() {
  const [board, setBoard] = useState(Array(9).fill(""));
  const [diff, setDiff] = useState("medium");
  const [streak, setStreak] = useState(0);
  const [best, setBest] = useState(0);
  const [msg, setMsg] = useState("your move (X)");
  const [locked, setLocked] = useState(false);
  const [over, setOver] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const t = useRef(null);
  useEffect(() => () => clearTimeout(t.current), []);

  const finish = (w) => {
    setOver(true); setLocked(true);
    if (w === "X") { const s = streak + 1; setStreak(s); setBest((b) => Math.max(b, s)); setMsg("you win! ★"); }
    else if (w === "O") { setStreak(0); setMsg("cpu wins — streak reset"); }
    else { setMsg("draw!"); }
  };

  const play = (i) => {
    if (locked || board[i] || over) return;
    const nb = board.slice(); nb[i] = "X"; setBoard(nb);
    let w = winner(nb);
    if (w) return finish(w);
    setLocked(true); setMsg("cpu thinking...");
    t.current = setTimeout(() => {
      const move = cpuMove(nb, diff);
      if (move != null) nb[move] = "O";
      setBoard(nb.slice());
      w = winner(nb);
      if (w) finish(w); else { setLocked(false); setMsg("your move (X)"); }
    }, 350);
  };

  const reset = () => { clearTimeout(t.current); setBoard(Array(9).fill("")); setLocked(false); setOver(false); setMsg("your move (X)"); };

  return (
    <div className="eb-game" data-testid="game-ttt">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">STREAK <b data-testid="ttt-streak">{streak}</b></span>
          <span className="eb-hud-item hot">BEST <b data-testid="ttt-best">{best}</b></span>
        </div>
        <div className="eb-diff" data-testid="ttt-diff">
          <span>CPU:</span>
          {["easy", "medium", "hard"].map((d) => (
            <button key={d} className={diff === d ? "on" : ""} onClick={() => { setDiff(d); reset(); }} data-testid={`ttt-diff-${d}`}>{d.toUpperCase()}</button>
          ))}
        </div>
        <div className="eb-canvas-wrap">
          <div className="eb-ttt-board">
            {board.map((v, i) => (
              <button key={i} className="eb-ttt-cell" onClick={() => play(i)} data-testid={`ttt-cell-${i}`}>
                {v === "X" && <X size={40} />}
                {v === "O" && <Circle size={34} />}
              </button>
            ))}
          </div>
          <div className="eb-ttt-msg" data-testid="ttt-msg">{msg}</div>
        </div>
        <div className="eb-controls">
          <button className="eb-btn" onClick={reset} data-testid="ttt-reset"><RotateCcw size={14} /> {over ? "NEXT GAME" : "RESTART"}</button>
          {best > 0 && <ScoreSubmit game="ttt" score={best} onSaved={() => setRefreshKey((k) => k + 1)} />}
        </div>
      </div>
      <Leaderboard game="ttt" refreshKey={refreshKey} />
    </div>
  );
}
