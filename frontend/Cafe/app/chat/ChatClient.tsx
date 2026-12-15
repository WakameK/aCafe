"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { drinkApi, type CrisisInfo, type DrinkOrder } from "../../lib/drinkApi";
import { useSosukeDevToggle } from "../../lib/useSosukeDevToggle";
import CafeShell from "../../components/CafeShell";
import DrinkCounter from "./DrinkCounter";
import MenuBoard from "./MenuBoard";
import ScorePanel, { type Turn } from "./ScorePanel";
import styles from "./page.module.css";
import { useDrinkActions } from "./useDrinkActions";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
const ANON_ID_KEY = "acafe_anon_id";
// 採点・頭の中(読み・検討)の表示などの開発用ツール。公開するときは NEXT_PUBLIC_SOSUKE_DEV=0 にして隠す
const DEV_TOOLS = process.env.NEXT_PUBLIC_SOSUKE_DEV !== "0";

type Source = { title: string; url: string };

type Message = { id: number; role: "user" | "bot"; content: string; sources?: Source[]; turn?: Turn };

type CrisisResource = {
  name: string;
  description?: string;
  tel?: string;
  url?: string;
};

type ChatResponse = {
  reply?: string;
  provider?: string;
  error?: string;
  crisis?: boolean;
  crisis_message?: string;
  resources?: CrisisResource[];
  // マスターが調べものをしたときだけ入る
  search?: { query: string; sources: Source[] };
  // ドリンクを頼んでいるときだけ入る
  order?: DrinkOrder;
  // このひとことでドリンクが出来上がったときだけ入る
  served_line?: string;
  // Ollama が答えたときだけ入る(採点用の1往復の記録)
  turn?: Turn;
  // まだ何も頼んでいないとき(まず一杯頼んでから話す)
  need_order?: boolean;
};

// サーバーから来た URL は http(s) のものだけリンクにする
const isHttpUrl = (url: string) => /^https?:\/\//.test(url);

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

export default function ChatClient() {
  const [messages, setMessages] = useState<Message[]>([
    { id: 0, role: "bot", content: "……(マスターが黙々と作業している)" },
  ]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // 一度表示した相談窓口は、そのセッション中は消さない
  const [crisis, setCrisis] = useState<{ message: string; resources: CrisisResource[] } | null>(null);
  // カウンターで頼んだ一杯(淹れている途中 / 手元にある)
  const [order, setOrder] = useState<DrinkOrder | null>(null);
  // 開発用:返答の下に頭の中と採点欄を出すか
  const [showDev, toggleDev] = useSosukeDevToggle();

  const seq = useRef(1);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [messages, sending]);

  const push = (role: Message["role"], content: string, sources?: Source[], turn?: Turn) =>
    setMessages((prev) => [...prev, { id: seq.current++, role, content, sources, turn }]);

  // 開発用: マスターが覚えている会話を消して、最初からにする(採点と手元の一杯は残る)
  const resetChat = async () => {
    if (sending) return;
    try {
      const res = await fetch(`${API_BASE}/api/sosuke/chat/reset/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ anon_id: getAnonId() }),
      });
      if (!res.ok) throw new Error();
      setMessages([{ id: seq.current++, role: "bot", content: "……(マスターが黙々と作業している)" }]);
      setError(null);
    } catch {
      setError("リセットできませんでした。");
    }
  };

  // 採点を保存したら、その返答の記録を差し替える
  const replaceTurn = (updated: Turn) =>
    setMessages((prev) => prev.map((m) => (m.turn?.turn_id === updated.turn_id ? { ...m, turn: updated } : m)));

  const showCrisis = (data: CrisisInfo) => {
    if (data.crisis && data.resources?.length) {
      setCrisis({ message: data.crisis_message ?? "", resources: data.resources });
    }
  };

  // ページを開き直しても、手元の一杯(淹れている途中も)を思い出す
  useEffect(() => {
    drinkApi
      .current()
      .then((data) => {
        setOrder(data.order);
        showCrisis(data);
      })
      .catch(() => {
        // ドリンクが取れなくても、マスターとは話せる
      });
  }, []);

  // 頼んだ・待ったときのマスターのひとことを、会話に流す
  const onDrinkUpdate = (lines: string[], next: DrinkOrder, crisisInfo?: CrisisInfo) => {
    lines.forEach((line) => push("bot", line));
    setOrder(next);
    if (crisisInfo) showCrisis(crisisInfo);
  };
  // 左の黒板と、チャット下の注文状況で同じ状態を使う
  const drinkActions = useDrinkActions(onDrinkUpdate);

  const send = async (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;

    const userMessageId = seq.current;
    push("user", text);
    setDraft("");
    setSending(true);
    setError(null);

    try {
      const res = await fetch(`${API_BASE}/api/sosuke/chat/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          anon_id: getAnonId(),
          message: text,
          // 手元の時計(マスターが おはよう/こんにちは/こんばんは を使い分ける)
          client_time: new Date().toISOString(),
          tz_offset: -new Date().getTimezoneOffset(),
        }),
      });
      const data: ChatResponse = await res.json().catch(() => ({}));

      showCrisis(data);
      if (data.need_order) {
        // 頼む前に話しかけたとき: 発言は取り下げて入力欄に戻し、マスターが一杯をすすめる
        setMessages((prev) => prev.filter((m) => m.id !== userMessageId));
        setDraft(text);
        setOrder(null);
        push("bot", data.error ?? "まずは一杯どうぞ。");
        return;
      }
      if (!res.ok || !data.reply) {
        setError(data.error ?? "マスターに声が届かなかったみたいです。少ししてからもう一度どうぞ。");
        return;
      }
      push("bot", data.reply, data.search?.sources.filter((s) => isHttpUrl(s.url)), data.turn);
      if (data.order) setOrder(data.order);
      if (data.served_line) push("bot", data.served_line);
    } catch {
      setError("サーバーにつながりませんでした。");
    } finally {
      setSending(false);
    }
  };

  return (
    <CafeShell
      title="カフェのマスターと話す"
      description="マスターに話しかけてください。"
      aside={<MenuBoard order={order} actions={drinkActions} disabled={sending} />}
    >
      <div className={styles.chatContainer}>
        <div className={styles.chatHeader}>
          <h3>☕ カフェのカウンター</h3>
          <p>マスターが黙々と作業している...</p>
        </div>

        {DEV_TOOLS && (
          <div className={styles.devBar}>
            <label>
              <input type="checkbox" checked={showDev} onChange={toggleDev} /> 頭の中・採点を表示
            </label>
            <a href={`${API_BASE}/api/sosuke/turns/export/?format=sft`}>学習用に書き出す</a>
            <button type="button" className={styles.devButton} onClick={resetChat} disabled={sending}>
              会話をリセット
            </button>
          </div>
        )}

        <div className={styles.chatBox} aria-live="polite">
          {messages.map((m) => (
            <div
              key={m.id}
              className={`${styles.chatMessage} ${m.role === "user" ? styles.user : styles.bot} ${
                DEV_TOOLS && showDev && m.turn ? styles.withScore : ""
              }`}
            >
              <div className={m.role === "user" ? styles.userBubble : styles.botBubble}>
                {m.content}
                {m.sources && m.sources.length > 0 && (
                  <details className={styles.sources}>
                    <summary>マスターが調べたもの</summary>
                    <ul>
                      {m.sources.map((s) => (
                        <li key={s.url}>
                          <a href={s.url} target="_blank" rel="noopener noreferrer">
                            {s.title || s.url}
                          </a>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
              {DEV_TOOLS && showDev && m.turn && (
                <ScorePanel turn={m.turn} anonId={getAnonId} onSaved={replaceTurn} />
              )}
            </div>
          ))}
          {sending && (
            <div className={`${styles.chatMessage} ${styles.bot}`}>
              <div className={`${styles.botBubble} ${styles.typing}`} role="status">
                {/* 点が順に浮かぶ「……」。淹れている途中なら、手を動かしながら考えている */}
                <span className={styles.typingDots} aria-hidden="true">
                  <span>・</span>
                  <span>・</span>
                  <span>・</span>
                </span>
                <span className={styles.typingText}>
                  {order?.status === "brewing" ? "(マスターが手を動かしながら考えている)" : "(マスターが考えている)"}
                </span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <DrinkCounter order={order} actions={drinkActions} disabled={sending} />

        {error && <p className={styles.error}>{error}</p>}

        <form className={styles.chatInputArea} onSubmit={send}>
          <input
            type="text"
            placeholder={order ? "マスターに話しかける..." : "まずは一杯頼んでから、話しかけてください"}
            value={draft}
            maxLength={2000}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button type="submit" disabled={sending || !draft.trim()}>
            送信
          </button>
        </form>
      </div>

      {crisis && (
        <aside className={styles.crisisPanel} aria-label="相談窓口のご案内">
          <h4>ひとりで抱えこまないでください</h4>
          {crisis.message && <p className={styles.crisisLead}>{crisis.message}</p>}
          <ul>
            {crisis.resources.map((r) => (
              <li key={r.name}>
                <div className={styles.crisisName}>
                  {r.url ? (
                    <a href={r.url} target="_blank" rel="noopener noreferrer">
                      {r.name}
                    </a>
                  ) : (
                    r.name
                  )}
                </div>
                {r.tel && (
                  <a className={styles.crisisTel} href={`tel:${r.tel.replace(/-/g, "")}`}>
                    📞 {r.tel}
                  </a>
                )}
                {r.description && <div className={styles.crisisDesc}>{r.description}</div>}
              </li>
            ))}
          </ul>
        </aside>
      )}
    </CafeShell>
  );
}
