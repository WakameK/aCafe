// マリモの「記憶」をブラウザ(localStorage)に保存するための小さなストア。
// いまはブラウザだけで完結させている。将来ログインユーザーごとに Django 側へ保存したくなったら、
// loadMarimo / saveMarimo の中身を API 呼び出しに差し替えればよい。

export type MarimoMood =
  | "idle" // ふつう。こっちを見ている
  | "gaze" // よそ見。窓の外とか、どこか遠くを眺めている
  | "happy" // 嬉しい。ぽーんと跳ねる
  | "petted" // 撫でられた。目を細めて毛がふわっと立つ
  | "lit" // 光をもらった。少しふくらんで明るい緑になる
  | "waiting" // 待ってた。久しぶりに来た人を見上げている(責める顔ではない)
  | "nestle" // 寄り添い。悲しい人のそばで、じっとする
  | "sleep"; // うとうと。のんびり中の昼寝

export type MarimoSave = {
  lastSeen: number; // 最後にトップページで一緒にいた時刻(ms)。0 なら初対面
  touches: number; // 撫でられた回数
  lights: number; // 光をもらった回数
  affection: number; // 懐き度。クリックで構ってもらえた日の数
  lastBondDay: string; // 最後に構ってもらえた日(YYYY-MM-DD)。1日1回だけ懐き度が上がる
  visitDays: string[]; // 来てくれた日(YYYY-MM-DD)
};

const STORAGE_KEY = "kuma.marimo.v1";
const MAX_VISIT_DAYS = 400;

const EMPTY_SAVE: MarimoSave = {
  lastSeen: 0,
  touches: 0,
  lights: 0,
  affection: 0,
  lastBondDay: "",
  visitDays: [],
};

export function loadMarimo(): MarimoSave {
  if (typeof window === "undefined") return { ...EMPTY_SAVE };
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...EMPTY_SAVE };
    const parsed = JSON.parse(raw) as Partial<MarimoSave>;
    return {
      lastSeen: typeof parsed.lastSeen === "number" ? parsed.lastSeen : 0,
      touches: typeof parsed.touches === "number" ? parsed.touches : 0,
      lights: typeof parsed.lights === "number" ? parsed.lights : 0,
      affection: typeof parsed.affection === "number" ? parsed.affection : 0,
      lastBondDay: typeof parsed.lastBondDay === "string" ? parsed.lastBondDay : "",
      visitDays: Array.isArray(parsed.visitDays) ? parsed.visitDays.slice(-MAX_VISIT_DAYS) : [],
    };
  } catch {
    // 保存領域が使えない環境(プライベートモード等)でも、マリモ自体は動くようにする
    return { ...EMPTY_SAVE };
  }
}

export function saveMarimo(save: MarimoSave): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(save));
  } catch {
    // 保存できなくても何もしない(マリモは死なない・責めない)
  }
}

export function todayKey(date = new Date()): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function withVisitToday(save: MarimoSave): MarimoSave {
  const today = todayKey();
  if (save.visitDays.includes(today)) return save;
  return { ...save, visitDays: [...save.visitDays, today].slice(-MAX_VISIT_DAYS) };
}

// 構ってもらえた日だけ懐き度が1上がる(同じ日に何回クリックしても1回分)。下がることはない
export function withBondToday(save: MarimoSave): MarimoSave {
  const today = todayKey();
  if (save.lastBondDay === today) return save;
  return { ...save, affection: save.affection + 1, lastBondDay: today };
}

// 懐き度と触れ合いで、ゆっくり大きくなる(最大 1.3 倍)。小さくなったり弱ったりはしない
export function growthScale(save: MarimoSave): number {
  const grow = save.affection * 0.01 + save.touches * 0.0004 + save.lights * 0.0008;
  return 1 + Math.min(0.3, grow);
}

// ---------------------------------------------------------------
// ほかの部品からマリモに「合図」を送るための仕組み。
// 例) トップページで悲しそうな様子を検知したら signalMarimo("sad")
//     → マリモがそっと寄ってきて寄り添う
// ---------------------------------------------------------------
export const MARIMO_SIGNAL_EVENT = "marimo:signal";

export type MarimoSignal = "sad" | "calm" | "happy";

export function signalMarimo(signal: MarimoSignal): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<MarimoSignal>(MARIMO_SIGNAL_EVENT, { detail: signal }));
}
