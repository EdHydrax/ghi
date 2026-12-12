import { useEffect, useRef, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";

const W = 460, H = 360, PADW = 78, PADH = 12, R = 7;
const ROWS = 5, COLS = 9, BW = 44, BH = 16, GAP = 4, TOP = 40, LEFT = 20;

export default function Breakout() {
  const canvas = useRef(null);
  const raf = useRef(null);
  const state = useRef(null);
  const [phase, setPhase] = useState("idle");
  const [score, setScore] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);

  const colours = ["#ff2fb9", "#00e5ff", "#b6ff00", "#ffd400", "#ff6a2b"];

  const init = () => {
    const bricks = [];
    for (let r = 0; r < ROWS; r++)
      for (let c = 0; c < COLS; c++)
        bricks.push({ x: LEFT + c * (BW + GAP), y: TOP + r * (BH + GAP), alive: true, col: colours[r] });
    state.current = {
      padX: W / 2 - PADW / 2,
      bx: W / 2, by: H - 40, vx: 3.2 * (Math.random() > 0.5 ? 1 : -1), vy: -3.4,
      bricks, lives: 3, score: 0,
    };
    setScore(0);
  };

  const draw = (ctx, s) => {
    ctx.fillStyle = "#0a0a0b"; ctx.fillRect(0, 0, W, H);
    s.bricks.forEach((b) => { if (b.alive) { ctx.fillStyle = b.col; ctx.fillRect(b.x, b.y, BW, BH); } });
    ctx.fillStyle = "#f4f4f0"; ctx.fillRect(s.padX, H - 20, PADW, PADH);
    ctx.beginPath(); ctx.arc(s.bx, s.by, R, 0, Math.PI * 2); ctx.fillStyle = "#b6ff00"; ctx.fill();
  };

  const loop = () => {
    const s = state.current; if (!s) return;
    s.bx += s.vx; s.by += s.vy;
    if (s.bx < R || s.bx > W - R) s.vx *= -1;
    if (s.by < R) s.vy *= -1;
    // paddle
    if (s.by > H - 20 - R && s.by < H - 20 + PADH && s.bx > s.padX && s.bx < s.padX + PADW && s.vy > 0) {
      s.vy *= -1; s.vx += ((s.bx - (s.padX + PADW / 2)) / (PADW / 2)) * 1.5;
    }
    // bricks
    for (const b of s.bricks) {
      if (b.alive && s.bx > b.x && s.bx < b.x + BW && s.by > b.y && s.by < b.y + BH) {
        b.alive = false; s.vy *= -1; s.score += 10; setScore(s.score); break;
      }
    }
    if (s.bricks.every((b) => !b.alive)) { setScore(s.score + 100); s.score += 100; return end(); }
    if (s.by > H) {
      s.lives -= 1;
      if (s.lives <= 0) return end();
      s.bx = W / 2; s.by = H - 40; s.vx = 3.2 * (Math.random() > 0.5 ? 1 : -1); s.vy = -3.4;
    }
    const ctx = canvas.current?.getContext("2d"); if (ctx) draw(ctx, s);
    raf.current = requestAnimationFrame(loop);
  };

  const end = () => { cancelAnimationFrame(raf.current); setPhase("over"); };

  const start = () => { init(); setPhase("playing"); cancelAnimationFrame(raf.current); raf.current = requestAnimationFrame(loop); };

  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  const move = (e) => {
    const s = state.current; if (!s || phase !== "playing") return;
    const rect = canvas.current.getBoundingClientRect();
    const clientX = e.touches ? e.touches[0].clientX : e.clientX;
    const x = (clientX - rect.left) * (W / rect.width);
    s.padX = Math.max(0, Math.min(W - PADW, x - PADW / 2));
  };

  return (
    <div className="eb-game" data-testid="game-breakout">
      <div className="eb-game-main">
        <div className="eb-hud"><span className="eb-hud-item">SCORE <b data-testid="breakout-score">{score}</b></span></div>
        <div className="eb-canvas-wrap">
          <canvas ref={canvas} width={W} height={H} className="eb-canvas" onMouseMove={move} onTouchMove={move} data-testid="breakout-canvas" />
          {phase === "idle" && (
            <div className="eb-canvas-overlay"><div className="eb-ov-title">BREAKOUT</div><p>move mouse to steer the paddle</p>
              <button className="eb-btn" onClick={start} data-testid="breakout-start"><Play size={14} /> START</button></div>
          )}
          {phase === "over" && (
            <div className="eb-canvas-overlay" data-testid="breakout-overlay"><div className="eb-ov-title">{score} PTS</div>
              <ScoreSubmit game="breakout" score={score} onSaved={() => setRefreshKey((k) => k + 1)} />
              <button className="eb-btn" onClick={start} data-testid="breakout-again"><RotateCcw size={14} /> AGAIN</button></div>
          )}
        </div>
      </div>
      <Leaderboard game="breakout" refreshKey={refreshKey} />
    </div>
  );
}
