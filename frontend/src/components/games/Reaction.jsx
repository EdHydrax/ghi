import { useEffect, useRef, useState } from "react";
import { Play, RotateCcw, Zap } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";

const ROUNDS = 5;

export default function Reaction() {
  const [phase, setPhase] = useState("idle"); // idle waiting ready tooSoon done
  const [times, setTimes] = useState([]);
  const [last, setLast] = useState(null);
  const [round, setRound] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const startRef = useRef(0);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  const arm = () => {
    setPhase("waiting");
    const delay = 900 + Math.random() * 2600;
    timer.current = setTimeout(() => {
      startRef.current = performance.now();
      setPhase("ready");
    }, delay);
  };

  const begin = () => { setTimes([]); setRound(0); setLast(null); arm(); };

  const tap = () => {
    if (phase === "idle" || phase === "done") return;
    if (phase === "waiting") { clearTimeout(timer.current); setPhase("tooSoon"); return; }
    if (phase === "tooSoon") { arm(); return; }
    if (phase === "ready") {
      const ms = Math.round(performance.now() - startRef.current);
      setLast(ms);
      const next = [...times, ms];
      setTimes(next);
      const r = round + 1;
      setRound(r);
      if (r >= ROUNDS) setPhase("done");
      else arm();
    }
  };

  const avg = times.length ? Math.round(times.reduce((a, b) => a + b, 0) / times.length) : 0;
  const score = avg ? Math.max(1, Math.round(100000 / avg)) : 0; // faster -> higher

  const label = {
    idle: "PRESS START", waiting: "wait for GREEN...", ready: "TAP NOW!",
    tooSoon: "too soon! tap to retry", done: `avg ${avg}ms`,
  }[phase];

  return (
    <div className="eb-game" data-testid="game-reaction">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">ROUND <b data-testid="reaction-round">{Math.min(round + (phase==="done"?0:1), ROUNDS)}/{ROUNDS}</b></span>
          <span className="eb-hud-item">LAST <b data-testid="reaction-last">{last != null ? last + "ms" : "--"}</b></span>
          <span className="eb-hud-item hot">AVG <b>{avg || "--"}</b></span>
        </div>
        <div className="eb-canvas-wrap">
          <button
            className={`eb-react-pad ${phase}`}
            onClick={phase === "idle" ? begin : tap}
            data-testid="reaction-pad"
          >
            <Zap size={34} />
            <span>{label}</span>
          </button>
          {phase === "done" && (
            <div className="eb-canvas-overlay" data-testid="reaction-overlay">
              <div className="eb-ov-title">{avg}ms</div>
              <p>score {score} · faster = higher</p>
              <ScoreSubmit game="reaction" score={score} onSaved={() => setRefreshKey((k) => k + 1)} />
              <button className="eb-btn" onClick={begin} data-testid="reaction-again"><RotateCcw size={14} /> GO AGAIN</button>
            </div>
          )}
        </div>
        <div className="eb-controls">
          <button className="eb-btn" onClick={begin} data-testid="reaction-start"><Play size={14} /> RESTART</button>
        </div>
      </div>
      <Leaderboard game="reaction" refreshKey={refreshKey} />
    </div>
  );
}
