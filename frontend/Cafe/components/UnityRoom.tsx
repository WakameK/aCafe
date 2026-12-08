"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { Unity, useUnityContext } from "react-unity-webgl";
import { useStoredName } from "@/lib/useStoredName";

type Props = {
  roomSlug: string;
};

// Unity から届くチャットログ用のイベント
type ChatEvent = {
  kind: "chat" | "joined" | "left" | "system" | "emote";
  id: string;
  name: string;
  text: string; // emote のときはエモート名(wave など)
  self: boolean;
};

type LogItem = ChatEvent & { key: number };

const MAX_LOG = 100;
const MAX_CHAT_LENGTH = 200;

// Unity側(EmoteAnimator)と同じIDを使う
const EMOTES = [
  { id: "wave", icon: "👋", label: "手を振る", verb: "手を振りました" },
  { id: "nod", icon: "🙂", label: "うなずく", verb: "うなずきました" },
  { id: "bow", icon: "🙇", label: "おじぎ", verb: "おじぎしました" },
  { id: "cheer", icon: "🙌", label: "よろこぶ", verb: "よろこんでいます" },
] as const;

function emoteLine(item: LogItem): string {
  const emote = EMOTES.find((e) => e.id === item.text);
  if (!emote) return "";
  const who = item.self ? "あなた" : `${item.name}さん`;
  return `${emote.icon} ${who}が${emote.verb}`;
}

export default function UnityRoom({ roomSlug }: Props) {
  const [playerName] = useStoredName();
  const {
    unityProvider,
    isLoaded,
    loadingProgression,
    sendMessage,
    addEventListener,
    removeEventListener,
  } = useUnityContext({
    loaderUrl: "/unity-room/Build/WebBuild.loader.js",
    dataUrl: "/unity-room/Build/WebBuild.data",
    frameworkUrl: "/unity-room/Build/WebBuild.framework.js",
    codeUrl: "/unity-room/Build/WebBuild.wasm",
  });

  const [log, setLog] = useState<LogItem[]>([]);
  const [draft, setDraft] = useState("");
  const [roomError, setRoomError] = useState<string | null>(null);
  const keyRef = useRef(0);
  const logRef = useRef<HTMLDivElement>(null);

  // ページを離れるときの片付け用に、最新の値を保持しておく
  const sendRef = useRef(sendMessage);
  const loadedRef = useRef(false);

  useEffect(() => {
    sendRef.current = sendMessage;
  }, [sendMessage]);

  useEffect(() => {
    loadedRef.current = isLoaded;
  }, [isLoaded]);

  // Unity → Next.js のイベントを受け取る
  useEffect(() => {
    const onChatEvent = (payload: unknown) => {
      if (typeof payload !== "string") return;
      let event: ChatEvent;
      try {
        event = JSON.parse(payload);
      } catch {
        return;
      }
      keyRef.current += 1;
      const key = keyRef.current;
      setLog((prev) => [...prev, { ...event, key }].slice(-MAX_LOG));
    };

    const onRoomError = (payload: unknown) => {
      if (payload === "not_found") {
        setRoomError("この部屋の焚火は、もう消えてしまったみたいです。");
      }
    };

    addEventListener("ChatEvent", onChatEvent);
    addEventListener("RoomError", onRoomError);
    return () => {
      removeEventListener("ChatEvent", onChatEvent);
      removeEventListener("RoomError", onRoomError);
    };
  }, [addEventListener, removeEventListener]);

  // 読み込みが終わったら部屋に入る
  useEffect(() => {
    if (isLoaded && roomSlug) {
      sendMessage("Network", "JoinRoom", JSON.stringify({ room: roomSlug, name: playerName }));
    }
  }, [isLoaded, roomSlug, playerName, sendMessage]);

  // ページを離れるときは退室する
  useEffect(() => {
    return () => {
      if (loadedRef.current) {
        sendRef.current("Network", "LeaveRoom");
      }
    };
  }, []);

  // 新しいログが来たら一番下までスクロールする
  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [log]);

  const sendChat = (e: FormEvent) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || !isLoaded) return;
    sendMessage("Network", "SendChat", text.slice(0, MAX_CHAT_LENGTH));
    setDraft("");
  };

  const sendEmote = (emoteId: string) => {
    if (!isLoaded) return;
    sendMessage("Network", "SendEmote", emoteId);
  };

  return (
    <div style={{ width: "100%", maxWidth: 1280, display: "flex", gap: 16, flexWrap: "wrap" }}>
      {/* 3D空間 */}
      <div style={{ flex: "3 1 640px", display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ position: "relative", width: "100%", aspectRatio: "16 / 9" }}>
          {!isLoaded && (
            <div
              style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              読み込み中… {Math.round(loadingProgression * 100)}%
            </div>
          )}
          <Unity
            unityProvider={unityProvider}
            style={{ width: "100%", height: "100%", visibility: isLoaded ? "visible" : "hidden" }}
          />
        </div>

        {/* エモート */}
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {EMOTES.map((emote, index) => (
            <button
              key={emote.id}
              type="button"
              onClick={() => sendEmote(emote.id)}
              disabled={!isLoaded}
              title={`${emote.label}(${index + 1}キー)`}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 6,
                padding: "8px 14px",
                borderRadius: 999,
                border: "1px solid #d8c8b0",
                background: "#fffaf2",
                color: "#3b2f25",
                cursor: isLoaded ? "pointer" : "default",
              }}
            >
              <span style={{ fontSize: 18 }}>{emote.icon}</span>
              <span>{emote.label}</span>
            </button>
          ))}
        </div>

        <p style={{ fontSize: 13, color: "#777", margin: 0 }}>
          画面をクリックすると、WASDキーで歩けます。1〜4キーでもエモートできます
        </p>
      </div>

      {/* チャット */}
      <div
        style={{
          flex: "1 1 260px",
          display: "flex",
          flexDirection: "column",
          border: "1px solid #d8c8b0",
          borderRadius: 12,
          background: "#fffaf2",
          minHeight: 360,
          maxHeight: 540,
        }}
      >
        <div
          ref={logRef}
          style={{ flex: 1, overflowY: "auto", padding: 12, display: "grid", gap: 8, alignContent: "start" }}
        >
          {roomError && <p style={{ color: "#c0392b", margin: 0 }}>{roomError}</p>}

          {log.map((item) => {
            if (item.kind === "chat") {
              return (
                <div key={item.key} style={{ textAlign: item.self ? "right" : "left" }}>
                  <div style={{ fontSize: 12, color: "#8a7a66" }}>{item.self ? "あなた" : item.name}</div>
                  <div
                    style={{
                      display: "inline-block",
                      padding: "6px 10px",
                      borderRadius: 10,
                      background: item.self ? "#f3d9b1" : "#ffffff",
                      border: "1px solid #e6d7c0",
                      whiteSpace: "pre-wrap",
                      wordBreak: "break-word",
                      textAlign: "left",
                    }}
                  >
                    {item.text}
                  </div>
                </div>
              );
            }

            const text =
              item.kind === "emote"
                ? emoteLine(item)
                : item.kind === "joined"
                  ? `${item.name}さんが焚火のそばに来ました`
                  : item.kind === "left"
                    ? `${item.name}さんが席を立ちました`
                    : item.text;

            if (!text) return null;

            return (
              <div key={item.key} style={{ fontSize: 12, color: "#8a7a66", textAlign: "center" }}>
                {text}
              </div>
            );
          })}
        </div>

        <form onSubmit={sendChat} style={{ display: "flex", gap: 6, padding: 10, borderTop: "1px solid #e6d7c0" }}>
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            maxLength={MAX_CHAT_LENGTH}
            placeholder={isLoaded ? "焚火を囲んで話す…" : "読み込み中…"}
            disabled={!isLoaded}
            style={{ flex: 1, padding: "8px 10px", borderRadius: 8, border: "1px solid #ccc" }}
          />
          <button type="submit" disabled={!isLoaded || !draft.trim()} style={{ padding: "8px 14px", borderRadius: 8 }}>
            送る
          </button>
        </form>
      </div>
    </div>
  );
}