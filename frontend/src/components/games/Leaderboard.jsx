import { useEffect, useState } from "react";
import { Trophy, Star } from "lucide-react";
import { getLeaderboard, getPB } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

export default function Leaderboard({ game, refreshKey = 0 }) {
  const { user } = useAuth();
  const [period, setPeriod] = useState("all");
  const [expanded, setExpanded] = useState(false);
  const [rows, setRows] = useState([]);
  const [pb, setPb] = useState(null);

  const limit = expanded ? 35 : 10;

  useEffect(() => {
    getLeaderboard(game, period, limit).then((d) => Array.isArray(d) && setRows(d)).catch(() => {});
  }, [game, period, limit, refreshKey]);

  useEffect(() => {
    if (user) getPB(game).then((d) => setPb(d.pb)).catch(() => setPb(null));
    else setPb(null);
  }, [game, user, refreshKey]);

  return (
    <aside className="eb-leaderboard" data-testid={`leaderboard-${game}`}>
      <h3><Trophy size={18} /> LEADERBOARD</h3>
      <div className="eb-lb-tabs">
        <button className={period === "all" ? "on" : ""} onClick={() => setPeriod("all")} data-testid={`lb-all-${game}`}>ALL-TIME</button>
        <button className={period === "week" ? "on" : ""} onClick={() => setPeriod("week")} data-testid={`lb-week-${game}`}>THIS WEEK</button>
      </div>

      {user && pb != null && (
        <div className="eb-pb" data-testid={`pb-${game}`}><Star size={13} /> your best: <b>{pb}</b></div>
      )}

      {rows.length === 0 && <div className="eb-muted">no scores yet. be the first ✦</div>}
      <ol>
        {rows.map((b, i) => (
          <li key={`${b.handle}-${b.timestamp}-${i}`} data-testid="lb-row" className={user && b.handle === user.username ? "me" : ""}>
            <span className="eb-lb-rank">{String(i + 1).padStart(2, "0")}</span>
            <span className="eb-lb-handle">{b.handle}</span>
            <span className="eb-lb-score">{b.score}</span>
          </li>
        ))}
      </ol>
      {rows.length >= 10 && (
        <button className="eb-lb-expand" onClick={() => setExpanded((e) => !e)} data-testid={`lb-expand-${game}`}>
          {expanded ? "SHOW TOP 10" : "SHOW TOP 35"}
        </button>
      )}
    </aside>
  );
}
