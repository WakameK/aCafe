"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import styles from "./page.module.css";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
// 採点・頭の中表示などの開発用ツール。公開するときは NEXT_PUBLIC_SOSUKE_DEV=0 にして隠す
const DEV_TOOLS = process.env.NEXT_PUBLIC_SOSUKE_DEV !== "0";
const ANON_ID_KEY = "acafe_anon_id"; // deskと同じIDを使う
const SHOW_THOUGHT_KEY = "acafe_show_thought";

type Turn = {
  turn_id: number;
  model: string;
  user_message: string;
  reading: string;
  deliberation: string;
  reply: string;
  raw: string;
  score: number | null;
  ideal: string;
  comment: string;
};

type Line =
  | { kind: "user"; text: string }
  | { kind: "sosuke"; turn: Turn }
  | { kind: "notice"; text: string };

function getAnonId(): string {
  try {
    const saved = window.localStorage.getItem(ANON_ID_KEY);
    if (saved) return saved;
    const created = crypto.randomUUID();
    window.localStorage.setItem(ANON_ID_KEY, created);
    return created;
  } catch {
    return crypto.randomUUID();
  }
}

function turnsToLines(turns: Turn[]): Line[] {
  return turns.flatMap((t) => [
    { kind: "user", text: t.user_message } as Line,
    { kind: "sosuke", turn: t } as Line,
  ]);
}

// ------------------------------------------------------------
// 採点欄(返答の吹き出しの下に出る)
// ------------------------------------------------------------
function ScorePanel({ turn, onSaved }: { turn: Turn; onSaved: (t: Turn) => void }) {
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
        body: JSON.stringify({ anon_id: getAnonId(), ...patch }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? res.statusText);
      onSaved(data);
      setStatus("保存しました");
    } catch (e) {
      setStatus(`保存できませんでした: ${(e as Error).message}`);
    }
  };

  const saveDetail = () => {
    // 生出力から何も変えていなければ模範解答としては送らない
    const editedIdeal = ideal.trim() === turn.raw.trim() ? "" : ideal;
    save({ ideal: editedIdeal, comment });
  };

  return (
    <div className={styles.scorePanel}>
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
            <button type="button" onClick={saveDetail}>
              保存
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ChatClient() {
  const [lines, setLines] = useState<Line[]>([]);
  const [input, setInput] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [model, setModel] = useState("");
  const [showThought, setShowThought] = useState(false);
  const boxRef = useRef<HTMLDivElement>(null);

  const loadHistory = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/sosuke/chat/?anon_id=${encodeURIComponent(getAnonId())}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? res.statusText);
      setModel(data.model);
      setLines([
        ...(data.opening_line ? [{ kind: "notice", text: data.opening_line } as Line] : []),
        ...turnsToLines(data.turns),
      ]);
    } catch (e) {
      setLines([{ kind: "notice", text: `バックエンドにつながりません(${(e as Error).message})` }]);
    }
  }, []);

  useEffect(() => {
    loadHistory();
    try {
      setShowThought(window.localStorage.getItem(SHOW_THOUGHT_KEY) === "1");
    } catch {}
  }, [loadHistory]);

  useEffect(() => {
    boxRef.current?.scrollTo({ top: boxRef.current.scrollHeight, behavior: "smooth" });
  }, [lines.length, waiting]);

  const toggleThought = () => {
    setShowThought((v) => {
      try {
        window.localStorage.setItem(SHOW_THOUGHT_KEY, v ? "0" : "1");
      } catch {}
      return !v;
    });
  };

  const replaceTurn = (updated: Turn) => {
    setLines((prev) =>
      prev.map((l) => (l.kind === "sosuke" && l.turn.turn_id === updated.turn_id ? { ...l, turn: updated } : l)),
    );
  };

  const send = async (e: FormEvent) => {
    e.preventDefault();
    const message = input.trim();
    if (!message || waiting) return;
    setInput("");
    setLines((prev) => [...prev, { kind: "user", text: message }]);
    setWaiting(true);
    try {
      const res = await fetch(`${API_BASE}/api/sosuke/chat/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ anon_id: getAnonId(), message }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error ?? res.statusText);
      setModel(data.model);
      setLines((prev) => [...prev, { kind: "sosuke", turn: data }]);
    } catch (err) {
      setLines((prev) => [...prev, { kind: "notice", text: `うまく届きませんでした: ${(err as Error).message}` }]);
    } finally {
      setWaiting(false);
    }
  };

  const reset = async () => {
    if (waiting) return;
    await fetch(`${API_BASE}/api/sosuke/chat/`, {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ anon_id: getAnonId() }),
    });
    loadHistory();
  };

  return (
    <div className={styles.chatContainer}>
      <div className={styles.chatHeader}>
        <h3>☕ カフェのマスター</h3>
        <p>マスターが黙々と作業している...</p>
      </div>

      {DEV_TOOLS && (
        <div className={styles.devBar}>
          <span>model: {model || "-"}</span>
          <label>
            <input type="checkbox" checked={showThought} onChange={toggleThought} /> 頭の中・採点を表示
          </label>
          <a href={`${API_BASE}/api/sosuke/turns/export/?format=sft`}>学習用に書き出す</a>
          <button type="button" onClick={reset} disabled={waiting}>
            会話をリセット
          </button>
        </div>
      )}

      <div className={styles.chatBox} ref={boxRef}>
        {lines.map((line, i) => {
          if (line.kind === "notice") {
            return (
              <p key={i} className={styles.notice}>
                {line.text}
              </p>
            );
          }
          if (line.kind === "user") {
            return (
              <div key={i} className={`${styles.chatMessage} ${styles.user}`}>
                <div className={styles.bubbleWrap}>
                  <div className={styles.userBubble}>{line.text}</div>
                </div>
              </div>
            );
          }
          const t = line.turn;
          const dev = DEV_TOOLS && showThought;
          return (
            <div key={`turn-${t.turn_id}`} className={`${styles.chatMessage} ${styles.bot}`}>
              <div className={styles.bubbleWrap}>
                {dev && (t.reading || t.deliberation) && (
                  <div className={styles.thought}>
                    {t.reading && (
                      <p>
                        <b>読み</b> {t.reading}
                      </p>
                    )}
                    {t.deliberation && (
                      <p>
                        <b>検討</b> {t.deliberation}
                      </p>
                    )}
                  </div>
                )}
                <div className={styles.botBubble}>{t.reply}</div>
                {dev && <ScorePanel turn={t} onSaved={replaceTurn} />}
              </div>
            </div>
          );
        })}
        {waiting && <p className={styles.notice}>(マスターがカップを拭きながら考えている…)</p>}
      </div>

      <form className={styles.chatInputArea} onSubmit={send}>
        <input
          type="text"
          placeholder="マスターに話しかける..."
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={waiting}
        />
        <button type="submit" disabled={waiting || !input.trim()}>
          送信
        </button>
      </form>
    </div>
  );
}
