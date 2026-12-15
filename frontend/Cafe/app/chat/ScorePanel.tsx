"use client";

import { useEffect, useState } from "react";
import styles from "./page.module.css";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

type Layers = { reading: string; deliberation: string; reply: string };

// マスターの1往復の記録(Django: sosuke/scoring.py の turn_to_dict)
export type Turn = Layers & {
  turn_id: number;
  model: string;
  raw: string;
  score: number | null;
  ideal: string;
  ideal_layers: Layers | null;
  comment: string;
};

type Choices = { intents: string[]; techniques: string[] };

// 意図・技法の一覧(prompts/intents.txt・techniques.txt)は、ページの中で1回だけ取りに行く
let choicesPromise: Promise<Choices> | null = null;
function loadChoices(): Promise<Choices> {
  if (!choicesPromise) {
    choicesPromise = fetch(`${API_BASE}/api/sosuke/turns/choices/`)
      .then((res) => (res.ok ? res.json() : { intents: [], techniques: [] }))
      .catch(() => {
        choicesPromise = null; // 次に開いたときにもう一度試す
        return { intents: [], techniques: [] };
      });
  }
  return choicesPromise;
}

// 三層を、学習データと同じ見出しの形に組み立てる。読み・検討が空なら返答だけ
function compose({ reading, deliberation, reply }: Layers): string {
  if (!reading.trim() && !deliberation.trim()) return reply.trim();
  return `【読み】${reading.trim()}\n【検討】${deliberation.trim()}\n【返答】${reply.trim()}`;
}

type Props = {
  turn: Turn;
  anonId: () => string;
  onSaved: (turn: Turn) => void;
};

/**
 * 返答の下に出す採点欄(開発用)。
 * 1〜5点はその場で保存。「直す」で読み・検討(意図や技法)・返答を別々に直して、なぜダメかと一緒に保存する。
 */
export default function ScorePanel({ turn, anonId, onSaved }: Props) {
  const original: Layers = { reading: turn.reading, deliberation: turn.deliberation, reply: turn.reply };
  const [open, setOpen] = useState(false);
  const [layers, setLayers] = useState<Layers>(turn.ideal_layers ?? original);
  const [comment, setComment] = useState(turn.comment);
  const [choices, setChoices] = useState<Choices | null>(null);
  const [status, setStatus] = useState("");

  useEffect(() => {
    if (!open || choices) return;
    let alive = true;
    loadChoices().then((c) => {
      if (alive) setChoices(c);
    });
    return () => {
      alive = false;
    };
  }, [open, choices]);

  const setLayer = (key: keyof Layers, value: string) => setLayers((prev) => ({ ...prev, [key]: value }));

  // 意図・技法を、検討の行として足す(同じ見出しの行があれば、そこに「、」でつなぐ)
  const addToDeliberation = (label: "意図" | "技法", value: string) =>
    setLayers((prev) => {
      const lines = prev.deliberation ? prev.deliberation.split("\n") : [];
      const idx = lines.findIndex((l) => l.startsWith(`${label}:`));
      if (idx >= 0) {
        if (lines[idx].includes(value)) return prev;
        lines[idx] = `${lines[idx]}、${value}`;
      } else {
        lines.push(`${label}: ${value}`);
      }
      return { ...prev, deliberation: lines.join("\n") };
    });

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

  const chipRow = (label: "意図" | "技法", items: string[]) =>
    items.length > 0 && (
      <div className={styles.chipRow}>
        <span className={styles.chipLabel}>{label}</span>
        {items.map((item) => (
          <button key={item} type="button" className={styles.chip} onClick={() => addToDeliberation(label, item)}>
            {item}
          </button>
        ))}
      </div>
    );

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
            読み(来談者の言葉から何を受け取ったか)
            <textarea value={layers.reading} onChange={(e) => setLayer("reading", e.target.value)} rows={2} />
          </label>
          <label>
            検討(どの意図・技法で、なぜそう返すか)
            <textarea
              value={layers.deliberation}
              onChange={(e) => setLayer("deliberation", e.target.value)}
              rows={3}
            />
          </label>
          {choices && (
            <div className={styles.chips}>
              {chipRow("意図", choices.intents)}
              {chipRow("技法", choices.techniques)}
            </div>
          )}
          <label>
            返答(来談者に見せる言葉)
            <textarea value={layers.reply} onChange={(e) => setLayer("reply", e.target.value)} rows={2} />
          </label>
          <label>
            なぜダメか / どこが良いか
            <textarea value={comment} onChange={(e) => setComment(e.target.value)} rows={3} />
          </label>
          <div className={styles.fixActions}>
            <button type="button" onClick={() => setLayers(original)}>
              元に戻す
            </button>
            <button type="button" onClick={() => save({ ideal: compose(layers), comment })}>
              保存
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
