import { useCallback, useEffect, useRef, useState } from "react";
import { Ship, Shuffle, Check, RotateCw, Coins, Trophy, Bot } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useVersus } from "@/hooks/useVersus";
import Lobby from "@/components/versus/Lobby";

const GRID = 10;
const SIZES = [5, 4, 3, 3, 2];
const NAMES = ["CARRIER", "BATTLESHIP", "CRUISER", "SUB", "PATROL"];
const key = (x, y) => `${x},${y}`;

function layoutCells(x, y, size, horiz) {
  const cells = [];
  for (let i = 0; i < size; i++) {
    const cx = horiz ? x + i : x;
    const cy = horiz ? y : y + i;
    if (cx >= GRID || cy >= GRID) return null;
    cells.push(key(cx, cy));
  }
  return cells;
}

function randomFleet() {
  const used = new Set();
  const fleet = [];
  SIZES.forEach((size) => {
    for (;;) {
      const horiz = Math.random() < 0.5;
      const x = Math.floor(Math.random() * (GRID - (horiz ? size - 1 : 0)));
      const y = Math.floor(Math.random() * (GRID - (horiz ? 0 : size - 1)));
      const cells = layoutCells(x, y, size, horiz);
      if (!cells || cells.some((c) => used.has(c))) continue;
      cells.forEach((c) => used.add(c));
      fleet.push(cells);
      break;
    }
  });
  return fleet;
}

export default function Battleships({ onLogin, solo = false }) {
  const { user, refreshUser } = useAuth();
  const [fleet, setFleet] = useState([]);              // array of cell arrays
  const [horiz, setHoriz] = useState(true);
  const [ready, setReady] = useState(false);
  const [oppReady, setOppReady] = useState(false);
  const [myHits, setMyHits] = useState({});            // cells of my board that were struck
  const [enemy, setEnemy] = useState({});              // cell -> "hit" | "miss"
  const [turn, setTurn] = useState(null);
  const [log, setLog] = useState([]);
  const meRef = useRef(null);

  const onMessage = useCallback((msg) => {
    if (msg.type === "matched") {
      meRef.current = msg.you.id;
      setFleet([]); setReady(false); setOppReady(false);
      setMyHits({}); setEnemy({}); setLog([]);
    }
    if (msg.type === "opponent_ready") setOppReady(true);
    if (msg.type === "start") setTurn(msg.turn);
    if (msg.type === "fire_result") {
      setTurn(msg.turn);
      const mine = msg.shooter === meRef.current;
      if (mine) setEnemy((e) => ({ ...e, [msg.cell]: msg.hit ? "hit" : "miss" }));
      else if (msg.hit) setMyHits((h) => ({ ...h, [msg.cell]: true }));
      else setMyHits((h) => ({ ...h, [`miss:${msg.cell}`]: true }));
      if (msg.sunk) {
        setLog((l) => [`${mine ? "you sank" : "they sank"} a ${msg.sunk}-cell ship`, ...l].slice(0, 6));
      }
    }
    if (msg.type === "result") refreshUser().catch(() => {});
  }, [refreshUser]);

  const { phase, info, connect, send, reset } = useVersus("battleships", onMessage);

  useEffect(() => {
    if (!solo || !user) return;
    connect({ mode: "solo" });
  }, [solo, !!user, connect]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!user) {
    return (
      <div className="eb-vs-lobby" data-testid="bs-need-login">
        <h3 className="eb-shop-head">ONLINE BATTLESHIPS</h3>
        <p className="eb-muted">log in to play other people (or a CPU) for coins.</p>
        <button className="eb-btn" onClick={onLogin} data-testid="bs-login">LOG IN</button>
      </div>
    );
  }

  if (phase === "idle" || phase === "queue" || phase === "room") {
    if (solo) {
      return (
        <div className="eb-vs-lobby" data-testid="bs-solo-loading">
          <h3 className="eb-shop-head">BATTLESHIPS — SOLO</h3>
          <p className="eb-muted">setting up your cpu opponent...</p>
        </div>
      );
    }
    return (
      <div className="eb-game-single" data-testid="game-battleships">
        <Lobby
          game="battleships"
          phase={phase}
          info={info}
          onConnect={connect}
          onPlayCpu={() => send({ type: "play_cpu" })}
          onCancel={reset}
        />
      </div>
    );
  }

  const used = new Set(fleet.flat());
  const nextIdx = fleet.length;
  const place = (x, y) => {
    if (ready || nextIdx >= SIZES.length) return;
    const cells = layoutCells(x, y, SIZES[nextIdx], horiz);
    if (!cells || cells.some((c) => used.has(c))) return;
    setFleet((f) => [...f, cells]);
  };
  const submit = () => {
    if (fleet.length !== SIZES.length) return;
    send({ type: "place", ships: fleet.map((cells) => ({ cells: cells.map((c) => c.split(",").map(Number)) })) });
    setReady(true);
  };
  const fire = (x, y) => {
    if (phase !== "playing" || turn !== meRef.current || enemy[key(x, y)]) return;
    send({ type: "fire", x, y });
  };

  const myTurn = turn === meRef.current;
  const result = info.result;

  return (
    <div className="eb-game-single" data-testid="game-battleships">
      <div className="eb-hud">
        <span className="eb-hud-item">
          {info.opponent?.cpu ? <Bot size={13} /> : <Ship size={13} />} VS <b data-testid="bs-opponent">{info.opponent?.username || "?"}</b>
        </span>
        {info.wager > 0 && <span className="eb-hud-item hot"><Coins size={13} /> POT <b data-testid="bs-pot">{info.pot}</b></span>}
        <span className="eb-hud-item" data-testid="bs-status">
          {phase === "over" ? "MATCH OVER" : phase === "playing" ? (myTurn ? "YOUR SHOT" : "THEIR SHOT") : ready ? "WAITING FOR THEM" : "PLACE YOUR FLEET"}
        </span>
      </div>

      {phase !== "playing" && phase !== "over" && (
        <div className="eb-vs-place">
          <div className="eb-controls">
            <button className="eb-toggle" onClick={() => setHoriz((h) => !h)} data-testid="bs-rotate">
              <RotateCw size={13} /> {horiz ? "HORIZONTAL" : "VERTICAL"}
            </button>
            <button className="eb-toggle" onClick={() => !ready && setFleet(randomFleet())} data-testid="bs-random">
              <Shuffle size={13} /> RANDOMISE
            </button>
            <button className="eb-toggle" onClick={() => !ready && setFleet([])} data-testid="bs-clear">CLEAR</button>
            <button className="eb-btn" onClick={submit} disabled={fleet.length !== SIZES.length || ready} data-testid="bs-ready">
              <Check size={13} /> {ready ? "READY ✓" : "READY"}
            </button>
          </div>
          <p className="eb-muted" data-testid="bs-next-ship">
            {nextIdx < SIZES.length ? `place your ${NAMES[nextIdx]} (${SIZES[nextIdx]})` : "fleet placed — hit READY"}
            {oppReady && " · opponent is ready"}
          </p>
        </div>
      )}

      <div className="eb-bs-boards">
        <div>
          <h4 className="eb-bs-label">YOUR FLEET</h4>
          <div className="eb-bs-grid" data-testid="bs-own-grid">
            {Array.from({ length: GRID * GRID }).map((_, i) => {
              const x = i % GRID, y = Math.floor(i / GRID);
              const k = key(x, y);
              const ship = used.has(k);
              const hit = myHits[k];
              const miss = myHits[`miss:${k}`];
              return (
                <button
                  key={k}
                  className={`eb-bs-cell ${ship ? "ship" : ""} ${hit ? "hit" : ""} ${miss ? "miss" : ""}`}
                  onClick={() => place(x, y)}
                  data-testid={`bs-own-${x}-${y}`}
                />
              );
            })}
          </div>
        </div>
        <div>
          <h4 className="eb-bs-label">ENEMY WATERS</h4>
          <div className={`eb-bs-grid ${myTurn && phase === "playing" ? "live" : ""}`} data-testid="bs-enemy-grid">
            {Array.from({ length: GRID * GRID }).map((_, i) => {
              const x = i % GRID, y = Math.floor(i / GRID);
              const k = key(x, y);
              return (
                <button
                  key={k}
                  className={`eb-bs-cell ${enemy[k] === "hit" ? "hit" : ""} ${enemy[k] === "miss" ? "miss" : ""}`}
                  onClick={() => fire(x, y)}
                  data-testid={`bs-enemy-${x}-${y}`}
                />
              );
            })}
          </div>
        </div>
      </div>

      {!!log.length && (
        <ul className="eb-vs-log" data-testid="bs-log">
          {log.map((l, i) => <li key={i}>{l}</li>)}
        </ul>
      )}

      {result && (
        <div className="eb-vs-result" data-testid="bs-result">
          <div className="eb-ov-title">{result.you_won ? "VICTORY" : "SUNK"}</div>
          <p>{result.winner} wins — {result.reason}</p>
          {result.you_won && (
            <p className="eb-ok" data-testid="bs-reward">
              <Trophy size={14} /> +{result.coins_awarded} coins
              {result.bounty_bonus > 0 && ` (incl. ${result.bounty_bonus} bounty)`}
            </p>
          )}
          <button className="eb-btn" onClick={reset} data-testid="bs-again">PLAY AGAIN</button>
        </div>
      )}
    </div>
  );
}
