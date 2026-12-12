import { useEffect, useState } from "react";
import { Heart, RotateCcw } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";
import { COUNTRIES } from "@/data/countries";

const shuffle = (a) => a.map((v) => [Math.random(), v]).sort((x, y) => x[0] - y[0]).map((p) => p[1]);

function makeQuestion() {
  const pool = shuffle(COUNTRIES);
  const answer = pool[0];
  const options = shuffle([answer, ...pool.slice(1, 4)]);
  return { answer, options };
}

export default function Flags() {
  const [phase, setPhase] = useState("idle");
  const [q, setQ] = useState(null);
  const [correct, setCorrect] = useState(0);
  const [lives, setLives] = useState(3);
  const [picked, setPicked] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  const begin = () => { setCorrect(0); setLives(3); setPicked(null); setQ(makeQuestion()); setPhase("playing"); };

  const choose = (opt) => {
    if (picked) return;
    setPicked(opt);
    const right = opt.name === q.answer.name;
    setTimeout(() => {
      if (right) { setCorrect((c) => c + 1); setQ(makeQuestion()); setPicked(null); }
      else {
        const l = lives - 1; setLives(l);
        if (l <= 0) setPhase("over");
        else { setQ(makeQuestion()); setPicked(null); }
      }
    }, right ? 350 : 800);
  };

  return (
    <div className="eb-game" data-testid="game-flags">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">CORRECT <b data-testid="flags-score">{correct}</b></span>
          <span className="eb-hud-item hot">LIVES <b data-testid="flags-lives">{"♥".repeat(Math.max(0, lives)) || "0"}</b></span>
        </div>
        <div className="eb-canvas-wrap">
          {phase === "idle" && (
            <button className="eb-click-pad" onClick={begin} data-testid="flags-start"><span>GUESS THE FLAG</span><small>3 lives · how far can you go?</small></button>
          )}
          {phase === "playing" && q && (
            <div className="eb-flags-wrap">
              <div className="eb-flag-big" data-testid="flags-flag">{q.answer.flag}</div>
              <div className="eb-flag-opts">
                {q.options.map((opt) => {
                  let cls = "";
                  if (picked) cls = opt.name === q.answer.name ? "right" : (opt.name === picked.name ? "wrong" : "");
                  return (
                    <button key={opt.name} className={`eb-flag-opt ${cls}`} onClick={() => choose(opt)} data-testid={`flags-opt-${opt.name}`}>{opt.name}</button>
                  );
                })}
              </div>
            </div>
          )}
          {phase === "over" && (
            <div className="eb-canvas-overlay" data-testid="flags-overlay">
              <div className="eb-ov-title">{correct} RIGHT</div>
              <ScoreSubmit game="flags" score={correct} onSaved={() => setRefreshKey((k) => k + 1)} />
              <button className="eb-btn" onClick={begin} data-testid="flags-again"><RotateCcw size={14} /> PLAY AGAIN</button>
            </div>
          )}
        </div>
      </div>
      <Leaderboard game="flags" refreshKey={refreshKey} />
    </div>
  );
}
