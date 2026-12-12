import { useCallback, useEffect, useState } from "react";
import { Delete, CornerDownLeft } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";
import { WORDS, WORD_SET } from "@/data/words";

const ROWS = 6, LEN = 5, MIN_WORDS = 5;
const KEYS = ["qwertyuiop", "asdfghjkl", "zxcvbnm"];

const pickWord = () => WORDS[Math.floor(Math.random() * WORDS.length)];

function mark(guess, answer) {
  const res = Array(LEN).fill("miss");
  const pool = answer.split("");
  for (let i = 0; i < LEN; i++) if (guess[i] === pool[i]) { res[i] = "hit"; pool[i] = null; }
  for (let i = 0; i < LEN; i++) {
    if (res[i] === "hit") continue;
    const j = pool.indexOf(guess[i]);
    if (j > -1) { res[i] = "near"; pool[j] = null; }
  }
  return res;
}

export default function Wordle() {
  const [answer, setAnswer] = useState(pickWord);
  const [guesses, setGuesses] = useState([]);
  const [cur, setCur] = useState("");
  const [state, setState] = useState("playing"); // playing|won|lost
  const [played, setPlayed] = useState(0);
  const [pointsTotal, setPointsTotal] = useState(0);
  const [note, setNote] = useState("");
  const [ended, setEnded] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  const avg = played ? pointsTotal / played : 0;
  const finalScore = Math.round(avg * 100);

  const letterStates = {};
  guesses.forEach((g) => {
    const m = mark(g, answer);
    g.split("").forEach((ch, i) => {
      const rank = { miss: 0, near: 1, hit: 2 };
      if (!letterStates[ch] || rank[m[i]] > rank[letterStates[ch]]) letterStates[ch] = m[i];
    });
  });

  const nextWord = () => {
    setAnswer(pickWord()); setGuesses([]); setCur(""); setState("playing"); setNote("");
  };

  const submit = useCallback(() => {
    if (state !== "playing") return;
    if (cur.length !== LEN) { setNote("5 letters needed"); return; }
    if (!WORD_SET.has(cur)) { setNote("not in the word list"); return; }
    const next = [...guesses, cur];
    setGuesses(next); setCur(""); setNote("");
    if (cur === answer) {
      setState("won");
      setPlayed((p) => p + 1);
      setPointsTotal((t) => t + (7 - next.length));
    } else if (next.length >= ROWS) {
      setState("lost");
      setPlayed((p) => p + 1);
    }
  }, [cur, guesses, answer, state]);

  const type = useCallback((ch) => {
    if (state !== "playing") return;
    setNote("");
    setCur((c) => (c.length < LEN ? c + ch : c));
  }, [state]);

  const back = useCallback(() => setCur((c) => c.slice(0, -1)), []);

  useEffect(() => {
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = e.target?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (e.key === "Enter") { e.preventDefault(); submit(); }
      else if (e.key === "Backspace") { e.preventDefault(); back(); }
      else if (/^[a-zA-Z]$/.test(e.key)) type(e.key.toLowerCase());
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [submit, back, type]);

  const rows = [];
  for (let r = 0; r < ROWS; r++) {
    if (r < guesses.length) rows.push({ word: guesses[r], marks: mark(guesses[r], answer) });
    else if (r === guesses.length && state === "playing") rows.push({ word: cur.padEnd(LEN, " "), marks: null });
    else rows.push({ word: "     ", marks: null });
  }

  return (
    <div className="eb-game" data-testid="game-wordle">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">WORDS <b data-testid="wordle-played">{played}</b></span>
          <span className="eb-hud-item">AVG <b data-testid="wordle-avg">{avg.toFixed(2)}</b></span>
          <span className="eb-hud-item hot">SCORE <b data-testid="wordle-score">{finalScore}</b></span>
        </div>

        <div className="eb-wordle" data-testid="wordle-board">
          {rows.map((row, r) => (
            <div className="eb-wordle-row" key={r}>
              {row.word.split("").slice(0, LEN).map((ch, i) => (
                <div
                  key={i}
                  className={`eb-wordle-cell ${row.marks ? row.marks[i] : ch !== " " ? "filled" : ""}`}
                  data-testid={`wordle-cell-${r}-${i}`}
                >{ch.trim().toUpperCase()}</div>
              ))}
            </div>
          ))}
        </div>

        {note && <div className="eb-err" data-testid="wordle-note">{note}</div>}

        {state === "playing" && !ended && (
          <div className="eb-wordle-keys" data-testid="wordle-keys">
            {KEYS.map((row, ri) => (
              <div className="eb-key-row" key={ri}>
                {ri === 2 && (
                  <button className="eb-key wide" onClick={submit} data-testid="wordle-enter"><CornerDownLeft size={14} /></button>
                )}
                {row.split("").map((ch) => (
                  <button
                    key={ch}
                    className={`eb-key ${letterStates[ch] || ""}`}
                    onClick={() => type(ch)}
                    data-testid={`wordle-key-${ch}`}
                  >{ch.toUpperCase()}</button>
                ))}
                {ri === 2 && (
                  <button className="eb-key wide" onClick={back} data-testid="wordle-back"><Delete size={14} /></button>
                )}
              </div>
            ))}
          </div>
        )}

        {state !== "playing" && !ended && (
          <div className="eb-wordle-end" data-testid="wordle-round-end">
            <div className="eb-ov-title">
              {state === "won" ? `SOLVED IN ${guesses.length} — +${7 - guesses.length}` : `IT WAS "${answer.toUpperCase()}"`}
            </div>
            <div className="eb-row-btns">
              <button className="eb-btn" onClick={nextWord} data-testid="wordle-next">NEXT WORD</button>
              <button
                className="eb-btn ghost"
                onClick={() => setEnded(true)}
                disabled={played < MIN_WORDS}
                data-testid="wordle-finish"
              >
                {played < MIN_WORDS ? `${MIN_WORDS - played} MORE TO BANK` : "BANK AVERAGE"}
              </button>
            </div>
          </div>
        )}

        {ended && (
          <div className="eb-wordle-end" data-testid="wordle-final">
            <div className="eb-ov-title">AVG {avg.toFixed(2)} / WORD</div>
            <p className="eb-muted">score = average points x100 over {played} words. 6 points for a one-guess solve.</p>
            {finalScore === 0
              ? <div className="eb-muted" data-testid="wordle-nothing">nothing to bank — solve at least one word first.</div>
              : <ScoreSubmit game="wordle" score={finalScore} onSaved={() => setRefreshKey((k) => k + 1)} />}
            <button
              className="eb-btn"
              onClick={() => { setEnded(false); setPlayed(0); setPointsTotal(0); nextWord(); }}
              data-testid="wordle-restart"
            >NEW RUN</button>
          </div>
        )}
      </div>
      <Leaderboard game="wordle" refreshKey={refreshKey} />
    </div>
  );
}
