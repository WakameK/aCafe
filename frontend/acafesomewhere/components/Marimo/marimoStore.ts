// マリモの「記憶」をブラウザ(localStorage)に保存するための小さなストア。
// いまはブラウザだけで完結させている。将来ログインユーザーごとに Django 側へ保存したくなったら、
// loadMarimo / saveMarimo の中身を API 呼び出しに差し替えればよい。

export type MarimoMood =
  | "idle" // ふつう。目の高さあたりでゆらゆら
  | "happy" // 嬉しい。ぽーんと跳ね上がる
  | "petted" // 撫でられた。目を細めて毛がふわっと立つ
  | "lit" // 光をもらった。少しふくらんで明るい緑になる
  | "waiting" // 床で待ってる。ほっとかれたときの姿(弱っているのではなく、待っている)
  | "nestle" // 寄り添い。悲しい人のそばに降りてきて、じっとする
  | "sleep"; // 寝てる。ユーザーが「寝かせる」を選んだとき

export type MarimoSave = {
  lastSeen: number; // 最後に一緒にいた時刻(ms)。0 なら初対面
  touches: number; // 撫でられた回数
  lights: number; // 光をもらった回数
  visitDays: string[]; // 来てくれた日(YYYY-MM-DD)。成長に使う
  asleep: boolean; // 寝かせたままかどうか
};

const STORAGE_KEY = "kuma.marimo.v1";
const MAX_VISIT_DAYS = 400;

const EMPTY_SAVE: MarimoSave = {
  lastSeen: 0,
  touches: 0,
  lights: 0,
  visitDays: [],
  asleep: false,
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
      visitDays: Array.isArray(parsed.visitDays) ? parsed.visitDays.slice(-MAX_VISIT_DAYS) : [],
      asleep: parsed.asleep === true,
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

// 通ってくれた日数と触れ合った回数で、ゆっくり大きくなる(最大 1.3 倍)。
// 小さくなったり弱ったりはしない。
export function growthScale(save: MarimoSave): number {
  const grow = save.visitDays.length * 0.006 + save.touches * 0.0004 + save.lights * 0.0008;
  return 1 + Math.min(0.3, grow);
}

// ---------------------------------------------------------------
// ほかのページからマリモに「合図」を送るための仕組み。
// 例) マスターとのチャットで悲しそうな発言を検知したら signalMarimo("sad")
//     → マリモがそばに降りてきて寄り添う
// ---------------------------------------------------------------
export const MARIMO_SIGNAL_EVENT = "marimo:signal";

export type MarimoSignal = "sad" | "calm" | "happy";

export function signalMarimo(signal: MarimoSignal): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<MarimoSignal>(MARIMO_SIGNAL_EVENT, { detail: signal }));
}
