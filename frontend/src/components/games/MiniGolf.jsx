import { useEffect, useRef, useState } from "react";
import { Play, RotateCcw, Flag } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";

const W = 460, H = 360, R = 7, HOLE_R = 11, HOLES = 18;

// tiny seeded rng so every hole is the same course for everyone
const rng = (seed) => () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff);

function buildHole(i) {
  const rand = rng((i + 1) * 7919);
  const tee = { x: 56, y: H - 56 };
  const hole = { x: 300 + rand() * 120, y: 50 + rand() * 120 };
  const walls = [];
  const count = 1 + Math.floor(rand() * 3) + (i > 8 ? 1 : 0);
  for (let k = 0; k < count; k++) {
    const vertical = rand() > 0.5;
    const w = vertical ? 16 : 60 + rand() * 90;
    const h = vertical ? 60 + rand() * 90 : 16;
    const x = 110 + rand() * 240, y = 50 + rand() * 230;
    walls.push({ x, y, w, h });
  }
  // never block the tee or the cup
  const clear = walls.filter((r) =>
    !(tee.x > r.x - 26 && tee.x < r.x + r.w + 26 && tee.y > r.y - 26 && tee.y < r.y + r.h + 26) &&
    !(hole.x > r.x - 26 && hole.x < r.x + r.w + 26 && hole.y > r.y - 26 && hole.y < r.y + r.h + 26));
  return { tee, hole, walls: clear, par: 3 };
}

export default function MiniGolf() {
  const canvas = useRef(null);
  const raf = useRef(null);
  const st = useRef(null);
  const [phase, setPhase] = useState("idle");
  const [holeNo, setHoleNo] = useState(1);
  const [strokes, setStrokes] = useState(0);
  const [totalStrokes, setTotalStrokes] = useState(0);
  const [points, setPoints] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);

  const loadHole = (i) => {
    const course = buildHole(i);
    st.current = { course, bx: course.tee.x, by: course.tee.y, vx: 0, vy: 0, drag: null, sunk: false };
    setHoleNo(i + 1); setStrokes(0);
    requestAnimationFrame(() => draw());
  };

  const draw = () => {
    const ctx = canvas.current?.getContext("2d");
    const s = st.current;
    if (!ctx || !s) return;
    ctx.fillStyle = "#0b1a0f"; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "#b6ff00"; ctx.lineWidth = 3; ctx.strokeRect(1.5, 1.5, W - 3, H - 3);

    s.course.walls.forEach((r) => {
      ctx.fillStyle = "#1d2b3a"; ctx.fillRect(r.x, r.y, r.w, r.h);
      ctx.strokeStyle = "#00e5ff"; ctx.lineWidth = 1.5; ctx.strokeRect(r.x, r.y, r.w, r.h);
    });

    const hl = s.course.hole;
    ctx.beginPath(); ctx.arc(hl.x, hl.y, HOLE_R, 0, Math.PI * 2);
    ctx.fillStyle = "#05050a"; ctx.fill();
    ctx.strokeStyle = "#ff2fb9"; ctx.lineWidth = 2; ctx.stroke();
    ctx.fillStyle = "#ff2fb9"; ctx.fillRect(hl.x + 1, hl.y - 26, 2, 20);
    ctx.fillRect(hl.x + 3, hl.y - 26, 12, 8);

    if (s.drag) {
      ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2; ctx.setLineDash([5, 5]);
      ctx.beginPath(); ctx.moveTo(s.bx, s.by); ctx.lineTo(s.drag.x, s.drag.y); ctx.stroke();
      ctx.setLineDash([]);
    }

    ctx.beginPath(); ctx.arc(s.bx, s.by, R, 0, Math.PI * 2);
    ctx.fillStyle = "#f4f4f0"; ctx.fill();
    ctx.strokeStyle = "#0b1a0f"; ctx.lineWidth = 1; ctx.stroke();
  };

  const sink = () => {
    const s = st.current;
    s.sunk = true;
    cancelAnimationFrame(raf.current);
    const used = strokes;
    setPoints((p) => p + Math.max(1, 8 - used));
    setTotalStrokes((t) => t + used);
    setTimeout(() => {
      if (holeNo >= HOLES) setPhase("over");
      else loadHole(holeNo);
    }, 650);
  };

  const step = () => {
    const s = st.current; if (!s || s.sunk) return;
    s.bx += s.vx; s.by += s.vy;
    s.vx *= 0.978; s.vy *= 0.978;

    if (s.bx < R) { s.bx = R; s.vx *= -0.8; }
    if (s.bx > W - R) { s.bx = W - R; s.vx *= -0.8; }
    if (s.by < R) { s.by = R; s.vy *= -0.8; }
    if (s.by > H - R) { s.by = H - R; s.vy *= -0.8; }

    s.course.walls.forEach((r) => {
      if (s.bx + R > r.x && s.bx - R < r.x + r.w && s.by + R > r.y && s.by - R < r.y + r.h) {
        const overL = s.bx + R - r.x, overR = r.x + r.w - (s.bx - R);
        const overT = s.by + R - r.y, overB = r.y + r.h - (s.by - R);
        const m = Math.min(overL, overR, overT, overB);
        if (m === overL) { s.bx = r.x - R; s.vx = -Math.abs(s.vx) * 0.8; }
        else if (m === overR) { s.bx = r.x + r.w + R; s.vx = Math.abs(s.vx) * 0.8; }
        else if (m === overT) { s.by = r.y - R; s.vy = -Math.abs(s.vy) * 0.8; }
        else { s.by = r.y + r.h + R; s.vy = Math.abs(s.vy) * 0.8; }
      }
    });

    const hl = s.course.hole;
    const d = Math.hypot(s.bx - hl.x, s.by - hl.y);
    const speed = Math.hypot(s.vx, s.vy);
    if (d < HOLE_R && speed < 4.2) { s.bx = hl.x; s.by = hl.y; s.vx = 0; s.vy = 0; draw(); return sink(); }

    draw();
    if (speed < 0.12) { s.vx = 0; s.vy = 0; return; }
    raf.current = requestAnimationFrame(step);
  };

  const pos = (e) => {
    const rect = canvas.current.getBoundingClientRect();
    const cx = e.touches ? e.touches[0].clientX : e.clientX;
    const cy = e.touches ? e.touches[0].clientY : e.clientY;
    return { x: (cx - rect.left) * (W / rect.width), y: (cy - rect.top) * (H / rect.height) };
  };

  const moving = () => {
    const s = st.current;
    return s && Math.hypot(s.vx, s.vy) > 0.12;
  };

  const onDown = (e) => {
    if (phase !== "playing" || moving()) return;
    st.current.drag = pos(e); draw();
  };
  const onMove = (e) => {
    if (phase !== "playing" || !st.current?.drag) return;
    st.current.drag = pos(e); draw();
  };
  const onUp = () => {
    const s = st.current;
    if (phase !== "playing" || !s?.drag) return;
    const dx = s.bx - s.drag.x, dy = s.by - s.drag.y;
    s.drag = null;
    const pw = Math.min(Math.hypot(dx, dy), 160) * 0.09;
    if (pw < 0.5) { draw(); return; }
    const a = Math.atan2(dy, dx);
    s.vx = Math.cos(a) * pw; s.vy = Math.sin(a) * pw;
    setStrokes((x) => x + 1);
    cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(step);
  };

  const start = () => {
    setPoints(0); setTotalStrokes(0); setPhase("playing"); loadHole(0);
  };

  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  return (
    <div className="eb-game" data-testid="game-golf">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">HOLE <b data-testid="golf-hole">{holeNo}/18</b></span>
          <span className="eb-hud-item">STROKES <b data-testid="golf-strokes">{strokes}</b></span>
          <span className="eb-hud-item hot">POINTS <b data-testid="golf-points">{points}</b></span>
        </div>
        <div className="eb-canvas-wrap">
          <canvas
            ref={canvas} width={W} height={H} className="eb-canvas" data-testid="golf-canvas"
            onMouseDown={onDown} onMouseMove={onMove} onMouseUp={onUp} onMouseLeave={onUp}
            onTouchStart={onDown} onTouchMove={onMove} onTouchEnd={onUp}
          />
          {phase === "idle" && (
            <div className="eb-canvas-overlay">
              <div className="eb-ov-title">MINI GOLF</div>
              <p>18 holes. drag back from the ball and let go to putt. fewer strokes = more points.</p>
              <button className="eb-btn" onClick={start} data-testid="golf-start"><Play size={14} /> TEE OFF</button>
            </div>
          )}
          {phase === "over" && (
            <div className="eb-canvas-overlay" data-testid="golf-overlay">
              <div className="eb-ov-title">{points} PTS</div>
              <p><Flag size={13} /> 18 holes in {totalStrokes} strokes</p>
              <ScoreSubmit game="golf" score={points} onSaved={() => setRefreshKey((k) => k + 1)} />
              <button className="eb-btn" onClick={start} data-testid="golf-again"><RotateCcw size={14} /> AGAIN</button>
            </div>
          )}
        </div>
      </div>
      <Leaderboard game="golf" refreshKey={refreshKey} />
    </div>
  );
}
