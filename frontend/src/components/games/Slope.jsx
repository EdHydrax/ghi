import { useEffect, useRef, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";

const W = 460, H = 360, HORIZON = 126, FOCAL = 230;
const ROAD_HALF = 0.62, BALL_R = 0.12, FAR = 30;
const LANES = [-0.42, -0.14, 0.14, 0.42];

const project = (ox, oz, camX) => {
  const s = FOCAL / (oz + 1);
  return { x: W / 2 + (ox - camX) * s, y: HORIZON + (H - HORIZON) * (1 / (oz + 1)), s };
};

export default function Slope() {
  const canvas = useRef(null);
  const raf = useRef(null);
  const st = useRef(null);
  const keys = useRef({});
  const stars = useRef([]);
  const [phase, setPhase] = useState("idle");
  const [score, setScore] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);

  if (!stars.current.length) {
    stars.current = Array.from({ length: 60 }, () => ({
      x: Math.random() * W, y: Math.random() * (HORIZON - 12), r: Math.random() * 1.4 + 0.3,
    }));
  }

  const init = () => {
    st.current = {
      bx: 0, vx: 0, dist: 0, speed: 0.26, obs: [], next: 7,
      cam: 0, trail: [], frame: 0, shake: 0,
    };
    setScore(0);
  };

  const draw = (s) => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    const cam = s.cam;
    const shake = s.shake > 0 ? (Math.random() - 0.5) * s.shake : 0;

    // ---- sky
    const sky = ctx.createLinearGradient(0, 0, 0, HORIZON);
    sky.addColorStop(0, "#04030c");
    sky.addColorStop(0.55, "#170b32");
    sky.addColorStop(1, "#3b1054");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, W, HORIZON);

    ctx.fillStyle = "rgba(255,255,255,.7)";
    stars.current.forEach((st2, i) => {
      const drift = (st2.x - cam * 40 - i * 0.2) % W;
      ctx.beginPath();
      ctx.arc(drift < 0 ? drift + W : drift, st2.y, st2.r, 0, Math.PI * 2);
      ctx.fill();
    });

    // distant sun
    const sunX = W / 2 - cam * 60;
    const sunG = ctx.createRadialGradient(sunX, HORIZON - 6, 4, sunX, HORIZON - 6, 74);
    sunG.addColorStop(0, "rgba(255,120,220,.95)");
    sunG.addColorStop(0.45, "rgba(255,47,185,.35)");
    sunG.addColorStop(1, "rgba(255,47,185,0)");
    ctx.fillStyle = sunG;
    ctx.fillRect(sunX - 80, HORIZON - 86, 160, 86);

    // ---- ground
    ctx.fillStyle = "#07060d";
    ctx.fillRect(0, HORIZON, W, H - HORIZON);

    const nl = project(-ROAD_HALF, 0, cam), nr = project(ROAD_HALF, 0, cam);
    const fl = project(-ROAD_HALF, FAR, cam), fr = project(ROAD_HALF, FAR, cam);

    // side walls for depth
    ctx.fillStyle = "#120a22";
    ctx.beginPath();
    ctx.moveTo(0, H); ctx.lineTo(nl.x + shake, nl.y); ctx.lineTo(fl.x + shake, fl.y); ctx.lineTo(0, fl.y);
    ctx.closePath(); ctx.fill();
    ctx.beginPath();
    ctx.moveTo(W, H); ctx.lineTo(nr.x + shake, nr.y); ctx.lineTo(fr.x + shake, fr.y); ctx.lineTo(W, fr.y);
    ctx.closePath(); ctx.fill();

    // road surface
    const road = ctx.createLinearGradient(0, fl.y, 0, H);
    road.addColorStop(0, "#0b0b16");
    road.addColorStop(1, "#191930");
    ctx.beginPath();
    ctx.moveTo(nl.x + shake, nl.y); ctx.lineTo(nr.x + shake, nr.y);
    ctx.lineTo(fr.x + shake, fr.y); ctx.lineTo(fl.x + shake, fl.y);
    ctx.closePath();
    ctx.fillStyle = road; ctx.fill();

    // glowing edges
    ctx.shadowColor = "#00e5ff"; ctx.shadowBlur = 12;
    ctx.strokeStyle = "#00e5ff"; ctx.lineWidth = 2.5;
    ctx.beginPath(); ctx.moveTo(nl.x + shake, nl.y); ctx.lineTo(fl.x + shake, fl.y); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(nr.x + shake, nr.y); ctx.lineTo(fr.x + shake, fr.y); ctx.stroke();
    ctx.shadowBlur = 0;

    // scrolling rungs (smooth, no wrap jitter)
    const gap = 2.4;
    const offset = s.dist % gap;
    for (let i = 0; i < 16; i++) {
      const oz = i * gap - offset + 0.4;
      if (oz <= 0.2 || oz > FAR) continue;
      const a = project(-ROAD_HALF, oz, cam), b = project(ROAD_HALF, oz, cam);
      const fade = Math.max(0, 1 - oz / FAR);
      ctx.strokeStyle = `rgba(182,255,0,${0.05 + fade * 0.22})`;
      ctx.lineWidth = Math.max(0.6, fade * 2);
      ctx.beginPath(); ctx.moveTo(a.x + shake, a.y); ctx.lineTo(b.x + shake, b.y); ctx.stroke();
    }

    // lane guides
    LANES.forEach((lx) => {
      const a = project(lx, 0.6, cam), b = project(lx, FAR, cam);
      ctx.strokeStyle = "rgba(255,255,255,.05)"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(a.x + shake, a.y); ctx.lineTo(b.x + shake, b.y); ctx.stroke();
    });

    // ---- obstacles (far to near, boxed with a lit top face)
    [...s.obs].sort((a, b) => b.oz - a.oz).forEach((o) => {
      if (o.oz < 0.08 || o.oz > FAR) return;
      const p = project(o.ox, o.oz, cam);
      const back = project(o.ox, o.oz + 0.9, cam);
      const w = 0.28 * p.s, h = 0.5 * p.s;
      const bw = 0.28 * back.s, bh = 0.5 * back.s;
      const fade = Math.max(0.25, 1 - o.oz / FAR);
      // top face
      ctx.fillStyle = `rgba(255,120,220,${0.35 * fade + 0.2})`;
      ctx.beginPath();
      ctx.moveTo(p.x - w / 2 + shake, p.y - h);
      ctx.lineTo(p.x + w / 2 + shake, p.y - h);
      ctx.lineTo(back.x + bw / 2 + shake, back.y - bh);
      ctx.lineTo(back.x - bw / 2 + shake, back.y - bh);
      ctx.closePath(); ctx.fill();
      // front face
      const grd = ctx.createLinearGradient(0, p.y - h, 0, p.y);
      grd.addColorStop(0, "#ff62d0");
      grd.addColorStop(1, "#8b0a58");
      ctx.fillStyle = grd;
      ctx.fillRect(p.x - w / 2 + shake, p.y - h, w, h);
      ctx.strokeStyle = `rgba(255,255,255,${0.35 * fade})`;
      ctx.lineWidth = 1;
      ctx.strokeRect(p.x - w / 2 + shake, p.y - h, w, h);
    });

    // ---- ball trail
    s.trail.forEach((t, i) => {
      const p = project(t.x, 0.4 + i * 0.16, cam);
      const r = BALL_R * p.s * (1 - i / (s.trail.length + 2));
      ctx.fillStyle = `rgba(182,255,0,${0.16 * (1 - i / s.trail.length)})`;
      ctx.beginPath(); ctx.arc(p.x + shake, p.y - r, Math.max(1, r), 0, Math.PI * 2); ctx.fill();
    });

    // ---- ball with shadow + highlight
    const bp = project(s.bx, 0.4, cam);
    const r = BALL_R * bp.s;
    ctx.fillStyle = "rgba(0,0,0,.55)";
    ctx.beginPath(); ctx.ellipse(bp.x + shake, bp.y, r * 1.05, r * 0.32, 0, 0, Math.PI * 2); ctx.fill();
    const bg = ctx.createRadialGradient(bp.x - r * 0.35 + shake, bp.y - r * 1.35, r * 0.2, bp.x + shake, bp.y - r, r);
    bg.addColorStop(0, "#f6ffd2");
    bg.addColorStop(0.5, "#b6ff00");
    bg.addColorStop(1, "#4f7a00");
    ctx.fillStyle = bg;
    ctx.beginPath(); ctx.arc(bp.x + shake, bp.y - r, r, 0, Math.PI * 2); ctx.fill();
    ctx.strokeStyle = "rgba(255,255,255,.65)"; ctx.lineWidth = 1.4; ctx.stroke();

    // speed vignette
    const vig = ctx.createRadialGradient(W / 2, H * 0.62, H * 0.32, W / 2, H * 0.62, H * 0.9);
    vig.addColorStop(0, "rgba(0,0,0,0)");
    vig.addColorStop(1, "rgba(0,0,0,.55)");
    ctx.fillStyle = vig; ctx.fillRect(0, 0, W, H);
  };

  const end = () => {
    cancelAnimationFrame(raf.current);
    setScore(Math.floor(st.current?.dist || 0));
    setPhase("over");
  };

  const loop = () => {
    const s = st.current;
    if (!s) return;
    s.frame += 1;
    const acc = 0.0045;
    if (keys.current.left) s.vx -= acc;
    if (keys.current.right) s.vx += acc;
    s.vx = Math.max(-0.05, Math.min(0.05, s.vx * 0.94));
    s.bx += s.vx;
    s.cam += (s.bx * 0.55 - s.cam) * 0.18;
    s.shake = Math.max(0, s.shake - 0.6);

    s.trail.unshift({ x: s.bx });
    if (s.trail.length > 7) s.trail.pop();

    s.speed = Math.min(0.68, 0.26 + s.dist / 2400);
    s.dist += s.speed;
    if (s.frame % 6 === 0) setScore(Math.floor(s.dist));

    if (Math.abs(s.bx) > ROAD_HALF + 0.04) return end();

    // move obstacles with a swept collision test so nothing tunnels through
    for (const o of s.obs) {
      const prev = o.oz;
      o.oz -= s.speed;
      const crossed = prev > 0.4 && o.oz <= 0.55;
      const inPlane = o.oz < 0.55 && o.oz > -0.25;
      if ((crossed || inPlane) && Math.abs(o.ox - s.bx) < BALL_R + 0.13) {
        s.shake = 8;
        draw(s);
        return end();
      }
    }
    s.obs = s.obs.filter((o) => o.oz > -1.2);

    s.next -= s.speed;
    if (s.next <= 0) {
      const open = LANES[Math.floor(Math.random() * LANES.length)];
      const blocked = LANES.filter((l) => l !== open && Math.random() > 0.35);
      blocked.forEach((ox) => s.obs.push({ ox, oz: FAR }));
      s.next = 3.6 - Math.min(1.9, s.dist / 850);
    }

    draw(s);
    raf.current = requestAnimationFrame(loop);
    return undefined;
  };

  const start = () => {
    init();
    setPhase("playing");
    cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(loop);
  };

  useEffect(() => {
    const down = (e) => {
      if (e.key === "ArrowLeft" || e.key === "a") { keys.current.left = true; e.preventDefault(); }
      if (e.key === "ArrowRight" || e.key === "d") { keys.current.right = true; e.preventDefault(); }
    };
    const up = (e) => {
      if (e.key === "ArrowLeft" || e.key === "a") keys.current.left = false;
      if (e.key === "ArrowRight" || e.key === "d") keys.current.right = false;
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
      cancelAnimationFrame(raf.current);
    };
  }, []);

  return (
    <div className="eb-game" data-testid="game-slope">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">DISTANCE <b data-testid="slope-score">{score}</b></span>
          <span className="eb-hud-item hot">ARROW KEYS</span>
        </div>
        <div className="eb-canvas-wrap">
          <canvas ref={canvas} width={W} height={H} className="eb-canvas" data-testid="slope-canvas" />
          {phase === "idle" && (
            <div className="eb-canvas-overlay">
              <div className="eb-ov-title">SLOPE</div>
              <p>roll down the neon tunnel. left / right arrow keys to steer. don't hit the blocks, don't fall off.</p>
              <button className="eb-btn" onClick={start} data-testid="slope-start"><Play size={14} /> START</button>
            </div>
          )}
          {phase === "over" && (
            <div className="eb-canvas-overlay" data-testid="slope-overlay">
              <div className="eb-ov-title">{score} M</div>
              <ScoreSubmit game="slope" score={score} onSaved={() => setRefreshKey((k) => k + 1)} />
              <button className="eb-btn" onClick={start} data-testid="slope-again"><RotateCcw size={14} /> AGAIN</button>
            </div>
          )}
        </div>
        <div className="eb-dpad">
          <button
            onMouseDown={() => { keys.current.left = true; }}
            onMouseUp={() => { keys.current.left = false; }}
            onTouchStart={() => { keys.current.left = true; }}
            onTouchEnd={() => { keys.current.left = false; }}
            data-testid="slope-left"
          >◀</button>
          <button
            onMouseDown={() => { keys.current.right = true; }}
            onMouseUp={() => { keys.current.right = false; }}
            onTouchStart={() => { keys.current.right = true; }}
            onTouchEnd={() => { keys.current.right = false; }}
            data-testid="slope-right"
          >▶</button>
        </div>
      </div>
      <Leaderboard game="slope" refreshKey={refreshKey} />
    </div>
  );
}
