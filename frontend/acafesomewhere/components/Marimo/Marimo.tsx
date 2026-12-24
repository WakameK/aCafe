"use client";

// 画面の右下でふわふわ浮いている、意思をもったマリモ。
// - 撫でる(マウスでなでる / 指でこする) → 目を細めて毛がふわっと立つ
// - クリック / タップ → 小さなメニュー(撫でる・光をあげる・寝かせる)
// - しばらくほっとかれる → 床に降りて「待ってる」。弱ったり死んだりはしない
// - 久しぶりに来る → 床から跳ね上がって喜ぶ(来なかった期間が長いほど大きく喜ぶ)
// - signalMarimo("sad") を受け取る → そばに降りてきて寄り添う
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
  withVisitToday,
} from "./marimoStore";
import type { MarimoMood, MarimoSave, MarimoSignal } from "./marimoStore";

// マリモが動ける範囲(画面右下の見えない箱)。この外には出ないので、本文の操作を邪魔しにくい
const ZONE_W = 200;
const ZONE_H = 260;
const BASE_SIZE = 84; // マリモの基本サイズ(px)。成長すると最大 1.3 倍

const IDLE_TO_WAITING_MS = 3 * 60 * 1000; // 3分ほっとかれたら床に降りて待つ
const REUNION_THRESHOLD_MS = 6 * 60 * 60 * 1000; // 6時間以上あいたら「再会」として喜ぶ
const PET_DISTANCE = 140; // この距離ぶんなでると「撫でられた」になる
const PET_WINDOW_MS = 900;

const PET_SOUNDS = ["ぷく", "ぽこぽこ", "…ぷぅ", "ぷくぷく"];
const HAPPY_SOUNDS = ["ぽこ！", "ぷくっ！", "ぽこぽこ！"];

type Bubble = { id: number; x: number; delay: number; r: number };

export default function Marimo() {
  const [save, setSave] = useState<MarimoSave | null>(null);
  const [mood, setMood] = useState<MarimoMood>("idle");
  const [menuOpen, setMenuOpen] = useState(false);
  const [wanderX, setWanderX] = useState(ZONE_W - BASE_SIZE - 10);
  const [wanderY, setWanderY] = useState(0);
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  const [sound, setSound] = useState<string | null>(null);

  const moodTimer = useRef<number | null>(null);
  const soundTimer = useRef<number | null>(null);
  const lastInteraction = useRef<number>(0);
  const bubbleId = useRef(0);
  const pointer = useRef({ down: false, startX: 0, startY: 0, lastX: 0, lastY: 0, moved: 0 });
  const petTrail = useRef({ distance: 0, since: 0, lastPetAt: 0 });

  // ---------- 小さな道具 ----------

  const clearMoodTimer = () => {
    if (moodTimer.current !== null) {
      window.clearTimeout(moodTimer.current);
      moodTimer.current = null;
    }
  };

  // 一定時間だけ別の気持ちになって、そのあと戻る
  const setMoodFor = useCallback((next: MarimoMood, ms: number, after: MarimoMood = "idle") => {
    clearMoodTimer();
    setMood(next);
    moodTimer.current = window.setTimeout(() => {
      setMood(after);
      moodTimer.current = null;
    }, ms);
  }, []);

  const puff = useCallback((count: number) => {
    const made: Bubble[] = Array.from({ length: count }, (_, i) => ({
      id: ++bubbleId.current,
      x: Math.random() * 60 - 30,
      delay: i * 120,
      r: 3 + Math.random() * 5,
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
      lastInteraction.current = now;

      if (loaded.asleep) {
        setMood("sleep");
        return;
      }

      if (loaded.lastSeen === 0) {
        // 初対面: ちょっとだけ跳ねてあいさつ
        setMoodFor("happy", 2000);
        puff(3);
        say("ぽこ");
        return;
      }

      if (absence >= REUNION_THRESHOLD_MS) {
        // 久しぶり: 床で待っていた姿から、跳ね上がって喜ぶ
        setMood("waiting");
        moodTimer.current = window.setTimeout(() => {
          const days = absence / (24 * 60 * 60 * 1000);
          const strength = Math.min(10, 3 + Math.floor(days * 2));
          setMoodFor("happy", 2400 + strength * 150);
          puff(strength);
          say(HAPPY_SOUNDS[Math.floor(Math.random() * HAPPY_SOUNDS.length)]);
        }, 1300);
      }
    }, 0);

    return () => {
      window.clearTimeout(startTimer);
      clearMoodTimer();
      if (soundTimer.current !== null) window.clearTimeout(soundTimer.current);
    };
  }, [puff, say, setMoodFor]);

  // ---------- 「最後に一緒にいた時刻」を記録しておく ----------

  useEffect(() => {
    if (!save) return;
    const stamp = () => updateSave((s) => ({ ...s, lastSeen: Date.now() }));
    const interval = window.setInterval(stamp, 60 * 1000);
    const onVisibility = () => {
      if (document.visibilityState === "hidden") stamp();
    };
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("pagehide", stamp);
    return () => {
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pagehide", stamp);
    };
    // save の中身が変わるたびに付け直す必要はないので、読み込み完了だけを見る
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [save !== null, updateSave]);

  // ---------- ゆらゆら漂う / ほっとかれたら床へ ----------

  useEffect(() => {
    const interval = window.setInterval(() => {
      if (mood === "idle") {
        if (Date.now() - lastInteraction.current > IDLE_TO_WAITING_MS) {
          setMood("waiting");
          return;
        }
        setWanderX(Math.round(Math.random() * (ZONE_W - BASE_SIZE * 1.3)));
        setWanderY(Math.round(Math.random() * 24 - 12));
      }
    }, 5000);
    return () => window.clearInterval(interval);
  }, [mood]);

  // ---------- ほかのページからの合図 ----------

  useEffect(() => {
    const onSignal = (event: Event) => {
      const signal = (event as CustomEvent<MarimoSignal>).detail;
      if (mood === "sleep") return; // 寝かせているときは起こさない
      if (signal === "sad") {
        // 一緒に泣き崩れるのではなく、そっと降りてきて隣にいる
        setMoodFor("nestle", 25 * 1000);
      } else if (signal === "happy") {
        setMoodFor("happy", 2200);
        puff(4);
      } else {
        clearMoodTimer();
        setMood("idle");
      }
    };
    window.addEventListener(MARIMO_SIGNAL_EVENT, onSignal);
    return () => window.removeEventListener(MARIMO_SIGNAL_EVENT, onSignal);
  }, [mood, puff, setMoodFor]);

  // ---------- 触れ合い ----------

  const wakeIfNeeded = (): boolean => {
    // 待っていた・寝ていたところに触れられたら、まず喜ぶ
    if (mood === "waiting") {
      setMoodFor("happy", 2400);
      puff(5);
      say(HAPPY_SOUNDS[Math.floor(Math.random() * HAPPY_SOUNDS.length)]);
      return true;
    }
    return false;
  };

  const pet = () => {
    const now = Date.now();
    if (now - petTrail.current.lastPetAt < 1200) return;
    petTrail.current.lastPetAt = now;
    touch();
    if (mood === "sleep") return; // 寝てる子は撫でても起こさない
    if (wakeIfNeeded()) return;
    setMoodFor("petted", 2200);
    puff(2);
    say(PET_SOUNDS[Math.floor(Math.random() * PET_SOUNDS.length)]);
    updateSave((s) => ({ ...s, touches: s.touches + 1 }));
  };

  const giveLight = () => {
    touch();
    setMenuOpen(false);
    setMoodFor("lit", 3200);
    puff(3);
    say("ぷくぅ…");
    updateSave((s) => ({ ...s, lights: s.lights + 1 }));
  };

  const toggleSleep = () => {
    touch();
    setMenuOpen(false);
    if (mood === "sleep") {
      updateSave((s) => ({ ...s, asleep: false }));
      setMoodFor("happy", 2000);
      puff(3);
      say("ぽこ");
    } else {
      clearMoodTimer();
      updateSave((s) => ({ ...s, asleep: true }));
      setMood("sleep");
    }
  };

  const onPointerDown = (e: PointerEvent<HTMLDivElement>) => {
    pointer.current = {
      down: true,
      startX: e.clientX,
      startY: e.clientY,
      lastX: e.clientX,
      lastY: e.clientY,
      moved: 0,
    };
    petTrail.current.distance = 0;
    petTrail.current.since = Date.now();
    e.currentTarget.setPointerCapture(e.pointerId);
  };

  const onPointerMove = (e: PointerEvent<HTMLDivElement>) => {
    const p = pointer.current;
    const dx = e.clientX - p.lastX;
    const dy = e.clientY - p.lastY;
    p.lastX = e.clientX;
    p.lastY = e.clientY;
    const step = Math.hypot(dx, dy);
    if (p.down) p.moved += step;

    // マウスはホバーしながら動かすだけで、指は押しながらこするとなでたことになる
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
    // ほとんど動いていなければ「クリック / タップ」
    if (p.moved < 8) {
      touch();
      if (!wakeIfNeeded()) setMenuOpen((open) => !open);
    }
  };

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      touch();
      if (!wakeIfNeeded()) setMenuOpen((open) => !open);
    } else if (e.key === "Escape") {
      setMenuOpen(false);
    }
  };

  // ---------- 表示 ----------

  if (!save) return null;

  const size = Math.round(BASE_SIZE * growthScale(save));
  const floorY = ZONE_H - size;

  // 気持ち = 高さ
  const moodY: Record<MarimoMood, number> = {
    happy: 20,
    lit: 50,
    idle: 90 + wanderY,
    petted: 95,
    nestle: floorY - 24,
    waiting: floorY,
    sleep: floorY,
  };
  const x = mood === "sleep" ? ZONE_W - size : Math.min(wanderX, ZONE_W - size);
  const y = Math.max(0, Math.min(moodY[mood], floorY));

  const label =
    mood === "sleep"
      ? "寝ているマリモ。押すとメニューが開きます"
      : "マリモ。なでると喜びます。押すとメニューが開きます";

  return (
    <div className={styles.zone} aria-live="polite">
      <div
        className={`${styles.marimo} ${styles[`mood_${mood}`]}`}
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
            <button type="button" role="menuitem" onClick={toggleSleep}>
              {mood === "sleep" ? "起こす" : "寝かせる"}
            </button>
            <button type="button" role="menuitem" className={styles.close} onClick={() => setMenuOpen(false)}>
              とじる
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
          aria-label={label}
          aria-haspopup="menu"
          aria-expanded={menuOpen}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={() => {
            pointer.current.down = false;
          }}
          onKeyDown={onKeyDown}
        >
          <div className={styles.float}>
            <div className={styles.squash}>
              <MarimoBody mood={mood} size={size} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
