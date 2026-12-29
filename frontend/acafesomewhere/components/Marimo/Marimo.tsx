"use client";

// トップページの店内画像の端っこで、勝手にのんびりしているマリモ。
// 昔のFlashサイトの隠しボタンみたいに「なんかいるな」→「クリックしたら懐いた」くらいの距離感。
//
// のんびり中(lazy):
//   ころころ転がる / うとうと昼寝 / 泡をぷくぷく / 窓の外をぼんやり眺める、を気ままに繰り返す。
//   こっちのことは気にしていない。マウスを乗せると「ん？」とこっちを見る。
// 懐いた(friendly):
//   クリックすると跳ねて喜び、少し浮いてこっちに寄ってくる。
//   撫でる(マウスでなでる / 指でこする)、もう一度押すとメニュー(撫でる・光をあげる・そっとしておく)。
//   しばらく構わないと、またのんびりに戻る(すねたり弱ったりはしない)。
// 久しぶり:
//   懐いたことのある子は、6時間以上あいて来ると、その場で見上げてから小さく跳ねる。
// しゃべらない。出すのは泡の音(ぽこ、ぷく)だけ。

import { useCallback, useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import MarimoBody from "./MarimoBody";
import styles from "./Marimo.module.css";
import {
  MARIMO_SIGNAL_EVENT,
  growthScale,
  loadMarimo,
  saveMarimo,
  withBondToday,
  withVisitToday,
} from "./marimoStore";
import type { MarimoMood, MarimoSave, MarimoSignal } from "./marimoStore";

// マリモがうろうろできる範囲(親要素の右下の見えない箱)
const SPOT_W = 170;
const SPOT_H = 130;
const BASE_SIZE = 58; // 基本サイズ(px)。懐くほど少しずつ大きくなる(最大1.3倍)

const FRIENDLY_TIMEOUT_MS = 45 * 1000; // 45秒構わないと、のんびりに戻る
const REUNION_THRESHOLD_MS = 6 * 60 * 60 * 1000; // 6時間以上あいたら「久しぶり」
const PET_DISTANCE = 120; // この距離ぶんなでると「撫でられた」になる
const PET_WINDOW_MS = 900;

type Phase = "lazy" | "friendly";
type Activity = "roll" | "nap" | "bubble" | "gaze";

const ACTIVITIES: Activity[] = ["roll", "nap", "bubble", "gaze"];
const ACTIVITY_MOOD: Record<Activity, MarimoMood> = {
  roll: "idle",
  nap: "sleep",
  bubble: "gaze",
  gaze: "gaze",
};

const PET_SOUNDS = ["ぷく", "ぽこぽこ", "…ぷぅ", "ぷくぷく"];
const HAPPY_SOUNDS = ["ぽこ！", "ぷくっ！", "ぽこぽこ！"];

type Bubble = { id: number; x: number; delay: number; r: number };

const pick = <T,>(list: readonly T[]): T => list[Math.floor(Math.random() * list.length)];

export default function Marimo() {
  const [save, setSave] = useState<MarimoSave | null>(null);
  const [phase, setPhase] = useState<Phase>("lazy");
  const [activity, setActivity] = useState<Activity>("gaze");
  const [overlay, setOverlay] = useState<MarimoMood | null>(null); // 一時的な気持ち(喜ぶ・撫でられた等)
  const [hovered, setHovered] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [driftX, setDriftX] = useState(SPOT_W - BASE_SIZE - 8);
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  const [sound, setSound] = useState<string | null>(null);

  const overlayTimer = useRef<number | null>(null);
  const soundTimer = useRef<number | null>(null);
  const lastInteraction = useRef<number>(0);
  const bubbleId = useRef(0);
  const pointer = useRef({ down: false, lastX: 0, lastY: 0, moved: 0 });
  const petTrail = useRef({ distance: 0, since: 0, lastPetAt: 0 });

  // ---------- 小さな道具 ----------

  const clearOverlayTimer = () => {
    if (overlayTimer.current !== null) {
      window.clearTimeout(overlayTimer.current);
      overlayTimer.current = null;
    }
  };

  // 一定時間だけ別の気持ちになって、そのあと普段の様子に戻る
  const showFor = useCallback((mood: MarimoMood, ms: number) => {
    clearOverlayTimer();
    setOverlay(mood);
    overlayTimer.current = window.setTimeout(() => {
      setOverlay(null);
      overlayTimer.current = null;
    }, ms);
  }, []);

  const puff = useCallback((count: number) => {
    const made: Bubble[] = Array.from({ length: count }, (_, i) => ({
      id: ++bubbleId.current,
      x: Math.random() * 40 - 20,
      delay: i * 120,
      r: 2.5 + Math.random() * 4,
    }));
    setBubbles((prev) => [...prev, ...made]);
    const ids = new Set(made.map((b) => b.id));
    window.setTimeout(() => {
      setBubbles((prev) => prev.filter((b) => !ids.has(b.id)));
    }, 1800 + count * 120);
  }, []);

  const say = useCallback((text: string) => {
    if (soundTimer.current !== null) window.clearTimeout(soundTimer.current);
    setSound(text);
    soundTimer.current = window.setTimeout(() => setSound(null), 1600);
  }, []);

  const updateSave = useCallback((fn: (s: MarimoSave) => MarimoSave) => {
    setSave((prev) => {
      if (!prev) return prev;
      const next = fn(prev);
      saveMarimo(next);
      return next;
    });
  }, []);

  const touch = () => {
    lastInteraction.current = Date.now();
  };

  // ---------- はじめて表示されたとき ----------

  useEffect(() => {
    // localStorage はブラウザでしか読めないので、マウント後に読み込む
    const startTimer = window.setTimeout(() => {
      const loaded = withVisitToday(loadMarimo());
      const now = Date.now();
      const absence = loaded.lastSeen === 0 ? 0 : now - loaded.lastSeen;
      const next = { ...loaded, lastSeen: now };
      saveMarimo(next);
      setSave(next);
      setActivity(pick(ACTIVITIES));

      // 懐いたことのある子だけ、久しぶりに来た人に気づく。
      // でも寄ってはこない(構うかどうかはユーザーが決める)
      if (loaded.affection > 0 && absence >= REUNION_THRESHOLD_MS) {
        setOverlay("waiting");
        overlayTimer.current = window.setTimeout(() => {
          showFor("happy", 1600);
          puff(Math.min(8, 2 + loaded.affection));
          say("ぽこ");
        }, 1500);
      }
    }, 0);

    return () => {
      window.clearTimeout(startTimer);
      clearOverlayTimer();
      if (soundTimer.current !== null) window.clearTimeout(soundTimer.current);
    };
  }, [puff, say, showFor]);

  // ---------- 「最後に一緒にいた時刻」を記録しておく ----------

  const loaded = save !== null;
  useEffect(() => {
    if (!loaded) return;
    const stamp = () => updateSave((s) => ({ ...s, lastSeen: Date.now() }));
    const interval = window.setInterval(stamp, 60 * 1000);
    window.addEventListener("pagehide", stamp);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("pagehide", stamp);
      stamp(); // ほかのページへ移るとき
    };
  }, [loaded, updateSave]);

  // ---------- のんびり中は、気ままにすることを変える ----------

  useEffect(() => {
    if (phase !== "lazy") return;
    let timer = 0;
    const next = () => {
      setActivity((prev) => pick(ACTIVITIES.filter((a) => a !== prev)));
      setDriftX(Math.round(Math.random() * (SPOT_W - BASE_SIZE * 1.3)));
      timer = window.setTimeout(next, 7000 + Math.random() * 5000);
    };
    timer = window.setTimeout(next, 7000 + Math.random() * 5000);
    return () => window.clearTimeout(timer);
  }, [phase]);

  // 泡をぷくぷく中は、ときどき泡を出す
  useEffect(() => {
    if (phase !== "lazy" || activity !== "bubble") return;
    const interval = window.setInterval(() => puff(1), 1800);
    return () => window.clearInterval(interval);
  }, [phase, activity, puff]);

  // ---------- 懐いたあと、しばらく構わないとのんびりに戻る ----------

  useEffect(() => {
    if (phase !== "friendly") return;
    const interval = window.setInterval(() => {
      if (Date.now() - lastInteraction.current > FRIENDLY_TIMEOUT_MS) {
        setMenuOpen(false);
        setPhase("lazy");
        setActivity("nap");
      }
    }, 3000);
    return () => window.clearInterval(interval);
  }, [phase]);

  // ---------- ほかの部品からの合図 ----------

  useEffect(() => {
    const onSignal = (event: Event) => {
      const signal = (event as CustomEvent<MarimoSignal>).detail;
      if (signal === "sad") {
        // 一緒に泣き崩れるのではなく、そっと寄ってきて隣にいる
        touch();
        setPhase("friendly");
        showFor("nestle", 25 * 1000);
      } else if (signal === "happy") {
        showFor("happy", 2000);
        puff(3);
      } else {
        clearOverlayTimer();
        setOverlay(null);
      }
    };
    window.addEventListener(MARIMO_SIGNAL_EVENT, onSignal);
    return () => window.removeEventListener(MARIMO_SIGNAL_EVENT, onSignal);
  }, [puff, showFor]);

  // ---------- 触れ合い ----------

  // のんびり中の子に構うと、懐く
  const befriend = () => {
    touch();
    setPhase("friendly");
    setMenuOpen(false);
    showFor("happy", 1800);
    puff(4);
    say(pick(HAPPY_SOUNDS));
    updateSave(withBondToday);
  };

  const pet = () => {
    const now = Date.now();
    if (now - petTrail.current.lastPetAt < 1200) return;
    petTrail.current.lastPetAt = now;
    if (phase === "lazy") {
      befriend();
      return;
    }
    touch();
    showFor("petted", 2200);
    puff(2);
    say(pick(PET_SOUNDS));
    updateSave((s) => ({ ...s, touches: s.touches + 1 }));
  };

  const giveLight = () => {
    touch();
    setMenuOpen(false);
    showFor("lit", 3200);
    puff(3);
    say("ぷくぅ…");
    updateSave((s) => ({ ...s, lights: s.lights + 1 }));
  };

  const leaveAlone = () => {
    setMenuOpen(false);
    clearOverlayTimer();
    setOverlay(null);
    setPhase("lazy");
    setActivity("nap");
  };

  const onPress = () => {
    if (phase === "lazy") befriend();
    else {
      touch();
      setMenuOpen((open) => !open);
    }
  };

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    pointer.current = { down: true, lastX: e.clientX, lastY: e.clientY, moved: 0 };
    petTrail.current.distance = 0;
    petTrail.current.since = Date.now();
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const p = pointer.current;
    const step = Math.hypot(e.clientX - p.lastX, e.clientY - p.lastY);
    p.lastX = e.clientX;
    p.lastY = e.clientY;
    if (p.down) p.moved += step;

    // なでるのは懐いてから。マウスはホバーで動かすだけ、指は押しながらこする
    if (phase !== "friendly") return;
    if (e.pointerType !== "mouse" && !p.down) return;
    const now = Date.now();
    if (now - petTrail.current.since > PET_WINDOW_MS) {
      petTrail.current.distance = 0;
      petTrail.current.since = now;
    }
    petTrail.current.distance += step;
    if (petTrail.current.distance > PET_DISTANCE) {
      petTrail.current.distance = 0;
      petTrail.current.since = now;
      pet();
    }
  };

  const onPointerUp = (e: PointerEvent<HTMLDivElement>) => {
    const p = pointer.current;
    p.down = false;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    if (p.moved < 8) onPress(); // ほとんど動いていなければクリック / タップ
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onPress();
    } else if (e.key === "Escape") {
      setMenuOpen(false);
    }
  };

  // ---------- 表示 ----------

  if (!save) return null;

  const size = Math.round(BASE_SIZE * growthScale(save));
  const floorY = SPOT_H - size;

  // マウスを乗せると「ん？」とこっちを見る
  const baseMood: MarimoMood =
    phase === "friendly" ? "idle" : hovered ? "idle" : ACTIVITY_MOOD[activity];
  const mood = overlay ?? baseMood;

  // 懐くと少し浮いて、内側(左)に寄ってくる
  const x = phase === "friendly" ? Math.max(0, SPOT_W - size - 60) : Math.min(driftX, SPOT_W - size);
  const y = mood === "happy" ? floorY - 44 : phase === "friendly" ? floorY - 26 : floorY;

  const stateClass = [
    styles[`mood_${mood}`],
    phase === "lazy" ? styles[`act_${activity}`] : styles.friendly,
    phase === "lazy" && hovered ? styles.noticed : "",
  ].join(" ");

  return (
    <div className={styles.spot}>
      <div
        className={`${styles.marimo} ${stateClass}`}
        style={{ transform: `translate(${x}px, ${y}px)`, width: size, height: size }}
      >
        {menuOpen ? (
          <div className={styles.menu} role="menu" aria-label="マリモとすること">
            <button type="button" role="menuitem" onClick={() => { setMenuOpen(false); pet(); }}>
              撫でる
            </button>
            <button type="button" role="menuitem" onClick={giveLight}>
              光をあげる
            </button>
            <button type="button" role="menuitem" onClick={leaveAlone}>
              そっとしておく
            </button>
          </div>
        ) : null}

        {sound ? <span className={styles.sound}>{sound}</span> : null}

        <div className={styles.bubbles} aria-hidden="true">
          {bubbles.map((b) => (
            <span
              key={b.id}
              className={styles.bubble}
              style={{
                left: `calc(50% + ${b.x}px)`,
                width: b.r * 2,
                height: b.r * 2,
                animationDelay: `${b.delay}ms`,
              }}
            />
          ))}
        </div>

        <div
          className={styles.hit}
          role="button"
          tabIndex={0}
          aria-label={
            phase === "lazy"
              ? "店の隅でのんびりしているマリモ。押すと懐きます"
              : "懐いたマリモ。なでると喜びます。押すとメニューが開きます"
          }
          aria-haspopup={phase === "friendly" ? "menu" : undefined}
          aria-expanded={phase === "friendly" ? menuOpen : undefined}
          onPointerEnter={() => setHovered(true)}
          onPointerLeave={() => setHovered(false)}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={() => {
            pointer.current.down = false;
          }}
          onKeyDown={onKeyDown}
        >
          <div className={styles.float}>
            <div className={styles.body}>
              <MarimoBody mood={mood} size={size} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
