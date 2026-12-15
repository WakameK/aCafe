"use client";

import { useState } from "react";
import styles from "./page.module.css";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

// マスターの1往復の記録(Django: sosuke/scoring.py の turn_to_dict)
export type Turn = {
  turn_id: number;
  model: string;
  reading: string;
  deliberation: string;
  raw: string;
  score: number | null;
  ideal: string;
  comment: string;
};

type Props = {
  turn: Turn;
  anonId: () => string;
  onSaved: (turn: Turn) => void;
};

/**
 * 返答の下に出す採点欄(開発用)。
 * 1〜5点はその場で保存。「直す」で模範解答(三層の形のまま)となぜダメかを書いて保存する。
 */
export default function ScorePanel({ turn, anonId, onSaved }: Props) {
  const [open, setOpen] = useState(false);
  const [ideal, setIdeal] = useState(turn.ideal || turn.raw);
  const [comment, setComment] = useState(turn.comment);
  const [status, setStatus] = useState("");

  const save = async (patch: Partial<Pick<Turn, "score" | "ideal" | "comment">>) => {
    setStatus("保存中…");
    try {
      const res = await fetch(`${API_BASE}/api/sosuke/turns/${turn.turn_id}/feedback/`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ anon_id: anonId(), ...patch }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error ?? res.statusText);
      onSaved(data as Turn);
      setStatus("保存しました");
    } catch (e) {
      setStatus(`保存できませんでした: ${(e as Error).message}`);
    }
  };

  return (
    <div className={styles.scorePanel}>
      {(turn.reading || turn.deliberation) && (
        <div className={styles.thought}>
          {turn.reading && (
            <p>
              <b>読み</b>
              {turn.reading}
            </p>
          )}
          {turn.deliberation && (
            <p>
              <b>検討</b>
              {turn.deliberation}
            </p>
          )}
        </div>
      )}

      <div className={styles.scoreRow}>
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            className={turn.score === n ? styles.scoreOn : undefined}
            onClick={() => save({ score: n })}
            aria-label={`${n}点`}
          >
            {n}
          </button>
        ))}
        <button type="button" className={styles.fixButton} onClick={() => setOpen((v) => !v)}>
          {open ? "閉じる" : turn.ideal || turn.comment ? "直しを見る" : "直す"}
        </button>
        {status && <span className={styles.scoreStatus}>{status}</span>}
      </div>

      {open && (
        <div className={styles.fixArea}>
          <label>
            模範解答(三層の形のまま直す)
            <textarea value={ideal} onChange={(e) => setIdeal(e.target.value)} rows={6} />
          </label>
          <label>
            なぜダメか / どこが良いか
            <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={3} />
          </label>
          <div className={styles.fixActions}>
            <button type="button" onClick={() => setIdeal(turn.raw)}>
              元に戻す
            </button>
            <button type="button" onClick={() => save({ ideal, comment })}>
              保存
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
