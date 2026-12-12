// カウンターのドリンク(Django: /api/sosuke/drinks/)とのやりとり
import { getAnonId } from "./atelierApi";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export type Drink = {
  id: string;
  name: string;
  meaning: string; // 頼むと伝わる気持ち
  flavor: string; // フレーバーテキスト
  steps: number; // 淹れる工程の数(= 話せる回数のめやす)
  note?: string; // 裏メニューだけ: はっきりした説明
  straw_choices?: { with: string; without: string }; // 裏メニューだけ
};

export type DrinkMenu = { drinks: Drink[]; secret: Drink[] };

export type DrinkLabel = { id: string; name: string; meaning: string };

export type DrinkOrder = {
  id: number;
  drink: DrinkLabel;
  public_drink: DrinkLabel; // 焚火でほかの人から見える飲みもの
  secret: boolean;
  straw: boolean | null;
  status: "brewing" | "served";
  steps: string[];
  step: number;
  step_name: string;
  can_offer: boolean; // 焚火に差し入れられるか
};

export type CrisisResource = { name: string; description?: string; tel?: string; url?: string };

export type CrisisInfo = {
  crisis?: boolean;
  crisis_message?: string;
  resources?: CrisisResource[];
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}/api/sosuke/drinks${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error ?? "マスターに声が届かなかったみたいです。");
  return data as T;
}

export const drinkApi = {
  menu: () => request<DrinkMenu>("/"),
  current: () =>
    request<{ order: DrinkOrder | null } & CrisisInfo>(`/current/?anon_id=${encodeURIComponent(getAnonId())}`),
  order: (drinkId: string, straw?: boolean) =>
    request<{ line: string; order: DrinkOrder } & CrisisInfo>("/order/", {
      method: "POST",
      body: JSON.stringify({ anon_id: getAnonId(), drink_id: drinkId, straw }),
    }),
  wait: () =>
    request<{ lines: string[]; order: DrinkOrder }>("/wait/", {
      method: "POST",
      body: JSON.stringify({ anon_id: getAnonId() }),
    }),
};
