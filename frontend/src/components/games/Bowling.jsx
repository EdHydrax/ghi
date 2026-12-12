import { useEffect, useRef, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import Leaderboard from "@/components/games/Leaderboard";
import ScoreSubmit from "@/components/games/ScoreSubmit";

const W = 300, H = 360, LANE_L = 40, LANE_R = 260;

const PINS = [
  { n: 1, x: 150, y: 140 },
  { n: 2, x: 137, y: 115 }, { n: 3, x: 163, y: 115 },
  { n: 4, x: 124, y: 90 }, { n: 5, x: 150, y: 90 }, { n: 6, x: 176, y: 90 },
  { n: 7, x: 111, y: 65 }, { n: 8, x: 137, y: 65 }, { n: 9, x: 163, y: 65 }, { n: 10, x: 189, y: 65 },
];

function scoreGame(rolls) {
  let total = 0, i = 0;
  for (let f = 0; f < 10; f++) {
    const a = rolls[i], b = rolls[i + 1], c = rolls[i + 2];
    if (a === undefined) break;
    if (a === 10) { total += 10 + (b || 0) + (c || 0); i += 1; }
    else if (b === undefined) { total += a; i += 2; }
    else if (a + b === 10) { total += 10 + (c || 0); i += 2; }
    else { total += a + b; i += 2; }
  }
  return total;
}

export default function Bowling() {
  const canvas = useRef(null);
  const raf = useRef(null);
  const st = useRef(null);
  const rif = useRef(0); // rolls used in the current frame
  const [phase, setPhase] = useState("idle"); // idle|aim|power|roll|frameEnd|over
  const [rolls, setRolls] = useState([]);
  const [frame, setFrame] = useState(1);
  const [standing, setStanding] = useState(PINS.map((p) => p.n));
  const [msg, setMsg] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const total = scoreGame(rolls);

  const draw = () => {
    const ctx = canvas.current?.getContext("2d");
    if (!ctx) return;
    const s = st.current || {};
    ctx.fillStyle = "#05050a"; ctx.fillRect(0, 0, W, H);
    // lane
    ctx.fillStyle = "#2a1c0d"; ctx.fillRect(LANE_L, 20, LANE_R - LANE_L, H - 20);
    ctx.strokeStyle = "#00e5ff"; ctx.lineWidth = 2;
    ctx.strokeRect(LANE_L, 20, LANE_R - LANE_L, H - 20);
    ctx.fillStyle = "#12121a"; ctx.fillRect(0, 20, LANE_L, H - 20); ctx.fillRect(LANE_R, 20, W - LANE_R, H - 20);

    // pins
    PINS.forEach((p) => {
      const up = (s.standing || standing).includes(p.n);
      ctx.beginPath(); ctx.arc(p.x, p.y, 7, 0, Math.PI * 2);
      ctx.fillStyle = up ? "#f4f4f0" : "#3a3a40"; ctx.fill();
      if (up) { ctx.strokeStyle = "#ff2fb9"; ctx.lineWidth = 1.5; ctx.stroke(); }
    });

    // aim marker
    if (s.aimX != null) {
      ctx.strokeStyle = "#b6ff00"; ctx.lineWidth = 1; ctx.setLineDash([4, 6]);
      ctx.beginPath(); ctx.moveTo(s.aimX, H - 30); ctx.lineTo(s.aimX, 140); ctx.stroke();
      ctx.setLineDash([]);
    }

    // ball
    const by = s.ballY != null ? s.ballY : H - 30;
    const bx = s.ballX != null ? s.ballX : (s.aimX != null ? s.aimX : 150);
    ctx.beginPath(); ctx.arc(bx, by, 11, 0, Math.PI * 2);
    ctx.fillStyle = "#b6ff00"; ctx.fill();
    ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 1.5; ctx.stroke();

    // power bar
    if (s.power != null) {
      ctx.fillStyle = "#1a1a22"; ctx.fillRect(12, 60, 14, 240);
      ctx.fillStyle = "#ff2fb9"; ctx.fillRect(12, 300 - s.power * 240, 14, s.power * 240);
      ctx.strokeStyle = "#f4f4f0"; ctx.lineWidth = 1; ctx.strokeRect(12, 60, 14, 240);
    }
  };

  const tickMeter = () => {
    const s = st.current; if (!s) return;
    if (s.mode === "aim") {
      s.aimX += s.aimDir * 2.6;
      if (s.aimX > LANE_R - 16) { s.aimX = LANE_R - 16; s.aimDir = -1; }
      if (s.aimX < LANE_L + 16) { s.aimX = LANE_L + 16; s.aimDir = 1; }
    } else if (s.mode === "power") {
      s.power += s.powDir * 0.022;
      if (s.power > 1) { s.power = 1; s.powDir = -1; }
      if (s.power < 0.05) { s.power = 0.05; s.powDir = 1; }
    }
    draw();
    raf.current = requestAnimationFrame(tickMeter);
  };

  const beginRollPhase = (keepStanding) => {
    st.current = {
      mode: "aim", aimX: 150, aimDir: 1, power: null, ballX: 150, ballY: H - 30,
      standing: keepStanding,
    };
    setPhase("aim"); setMsg("");
    cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(tickMeter);
  };

  const resolvePins = (impactX, power) => {
    const s = st.current;
    let left = [...s.standing];
    const strikeZone = Math.abs(impactX - 150) < 7 && power > 0.78 && left.length === 10;
    if (strikeZone) return [];
    const knocked = new Set();
    left.forEach((n) => {
      const p = PINS.find((q) => q.n === n);
      const dx = Math.abs(p.x - impactX);
      const sigma = 22 + power * 34;
      const rowFade = 1 - (140 - p.y) / 360;
      const prob = Math.min(0.97, power * 1.25 * Math.exp(-(dx * dx) / (2 * sigma * sigma)) * rowFade);
      if (Math.random() < prob) knocked.add(n);
    });
    // chain reaction from fallen pins
    [...knocked].forEach((n) => {
      const p = PINS.find((q) => q.n === n);
      left.forEach((m) => {
        if (knocked.has(m)) return;
        const q = PINS.find((z) => z.n === m);
        if (Math.hypot(p.x - q.x, p.y - q.y) < 30 && Math.random() < 0.42 * power + 0.12) knocked.add(m);
      });
    });
    return left.filter((n) => !knocked.has(n));
  };

  const rollBall = () => {
    const s = st.current;
    const targetX = s.aimX, power = s.power;
    s.mode = "roll"; setPhase("roll");
    cancelAnimationFrame(raf.current);
    const speed = 3 + power * 6;
    const animate = () => {
      s.ballY -= speed;
      s.ballX = targetX;
      draw();
      if (s.ballY > 150) { raf.current = requestAnimationFrame(animate); return; }
      const before = s.standing.length;
      const after = resolvePins(targetX, power);
      s.standing = after;
      draw();
      finishRoll(before - after.length, after);
    };
    raf.current = requestAnimationFrame(animate);
  };

  const finishRoll = (knocked, after) => {
    const next = [...rolls, knocked];
    setRolls(next);
    setStanding(after);
    rif.current += 1;
    const n = rif.current;
    const all = PINS.map((p) => p.n);

    if (knocked === 10 && n === 1) setMsg("STRIKE!");
    else if (after.length === 0) setMsg("SPARE!");
    else setMsg(`${knocked} down`);

    setTimeout(() => {
      if (frame < 10) {
        if (knocked === 10 || n === 2) { rif.current = 0; setFrame((f) => f + 1); beginRollPhase(all); }
        else beginRollPhase(after);
        return;
      }
      const tenth = next.slice(next.length - n);
      const bonus = tenth[0] === 10 || (n >= 2 && tenth[0] + tenth[1] === 10);
      if (n === 1 || (n === 2 && bonus)) {
        beginRollPhase(after.length === 0 ? all : after);
      } else {
        cancelAnimationFrame(raf.current);
        setPhase("over");
      }
    }, 900);
  };

  const tap = () => {
    const s = st.current; if (!s) return;
    if (s.mode === "aim") { s.mode = "power"; s.power = 0.05; s.powDir = 1; setPhase("power"); }
    else if (s.mode === "power") rollBall();
  };

  const start = () => {
    setRolls([]); setFrame(1); setStanding(PINS.map((p) => p.n)); setMsg("");
    rif.current = 0;
    beginRollPhase(PINS.map((p) => p.n));
  };

  useEffect(() => {
    const key = (e) => { if (e.code === "Space" && ["aim", "power"].includes(phase)) { e.preventDefault(); tap(); } };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [phase]);

  useEffect(() => () => cancelAnimationFrame(raf.current), []);

  return (
    <div className="eb-game" data-testid="game-bowling">
      <div className="eb-game-main">
        <div className="eb-hud">
          <span className="eb-hud-item">FRAME <b data-testid="bowling-frame">{Math.min(frame, 10)}/10</b></span>
          <span className="eb-hud-item">SCORE <b data-testid="bowling-score">{total}</b></span>
          <span className="eb-hud-item hot">PINS <b data-testid="bowling-pins">{standing.length}</b></span>
        </div>
        <div className="eb-canvas-wrap">
          <canvas ref={canvas} width={W} height={H} className="eb-canvas" data-testid="bowling-canvas" />
          {phase === "idle" && (
            <div className="eb-canvas-overlay">
              <div className="eb-ov-title">BOWLING</div>
              <p>tap once to lock your aim, tap again to lock the power. 10 frames, strikes and spares count.</p>
              <button className="eb-btn" onClick={start} data-testid="bowling-start"><Play size={14} /> BOWL</button>
            </div>
          )}
          {phase === "over" && (
            <div className="eb-canvas-overlay" data-testid="bowling-overlay">
              <div className="eb-ov-title">{total} PTS</div>
              <ScoreSubmit game="bowling" score={total} onSaved={() => setRefreshKey((k) => k + 1)} />
              <button className="eb-btn" onClick={start} data-testid="bowling-again"><RotateCcw size={14} /> AGAIN</button>
            </div>
          )}
        </div>
        {["aim", "power", "roll"].includes(phase) && (
          <div className="eb-bowl-controls">
            <button className="eb-btn" onClick={tap} disabled={phase === "roll"} data-testid="bowling-lock">
              {phase === "aim" ? "LOCK AIM" : phase === "power" ? "THROW" : "ROLLING…"}
            </button>
            {msg && <span className="eb-bowl-msg" data-testid="bowling-msg">{msg}</span>}
          </div>
        )}
      </div>
      <Leaderboard game="bowling" refreshKey={refreshKey} />
    </div>
  );
}
