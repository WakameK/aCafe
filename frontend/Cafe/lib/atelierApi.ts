// 彩花のアトリエ(Django: /api/atelier/)とやりとりする関数と型

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";
const ANON_ID_KEY = "acafe_anon_id"; // desk と同じキー(同じ人として扱われる)

export const EMOTIONS = ["sadness", "anger", "anxiety", "loneliness", "joy", "calm"] as const;
export type Emotion = (typeof EMOTIONS)[number];

export const EMOTION_LABELS: Record<Emotion, string> = {
  sadness: "悲しみ",
  anger: "怒り",
  anxiety: "不安",
  loneliness: "寂しさ",
  joy: "喜び",
  calm: "安らぎ",
};

export type SculptureParams = {
  version: number;
  emotions: Record<Emotion, number>;
  dominant: Emotion;
  valence: number; // -1(つらい) 〜 1(うれしい)
  arousal: number; // 0(静か) 〜 1(ざわつき)
  intensity: number; // 0 〜 1(重さ・大きさ)
  palette: string[];
  fused?: boolean;
  strata?: string[]; // 欠片から生まれた作品の、地層になる色
};

export type Sculpture = {
  id: number;
  title: string;
  params: SculptureParams;
  seed: number;
  is_fused: boolean;
  fragment_count: number;
  created_at: string;
  is_mine: boolean;
  note?: string;
  // 以下は本人にだけ返ってくる
  status?: "displayed" | "stored";
  source?: "sosuke" | "desk";
  alias?: string;
  ayaka_title?: string;
};

export type TankState = { count: number; capacity: number; colors: string[] };

export function getAnonId(): string {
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

export class AtelierApiError extends Error {
  // reason: サーバーが教えてくれた失敗の理由(例: 「Ollamaにつながりません」)
  constructor(public status: number, message: string, public reason?: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}/api/atelier${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new AtelierApiError(res.status, data.error ?? `HTTP ${res.status}`, data.reason);
  return data as T;
}

function post<T>(path: string, body: Record<string, unknown>): Promise<T> {
  return request<T>(path, { method: "POST", body: JSON.stringify({ anon_id: getAnonId(), ...body }) });
}

export const atelierApi = {
  gallery: () =>
    request<{ sculptures: Sculpture[]; tank: TankState }>(`/gallery/?anon_id=${encodeURIComponent(getAnonId())}`),
  storage: () => request<{ sculptures: Sculpture[] }>(`/storage/?anon_id=${encodeURIComponent(getAnonId())}`),
  tank: () => request<TankState>("/tank/"),
  update: (id: number, changes: { title?: string; alias?: string; status?: "displayed" | "stored" }) =>
    post<Sculpture>(`/sculptures/${id}/`, changes),
  breakIt: (id: number, keepFragment: boolean) =>
    post<{ broken: boolean; kept_fragment: boolean; fusing: boolean; tank: TankState }>(`/sculptures/${id}/break/`, {
      keep_fragment: keepFragment,
    }),
  listen: () => post<Sculpture>("/listen/", {}),
};
