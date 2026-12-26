// くまの情報提供書(Django: /api/sosuke/sheets/)とのやりとり
import { getAnonId } from "./atelierApi";
import type { CrisisInfo } from "./drinkApi";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export const SUICIDAL_FIELD = "suicidalIdeation";
export const MAX_FIELD_TEXT = 1000;
export const MAX_PERSON_NAME = 40;

export type SheetQuote = { id: string; date: string; text: string; hidden: boolean };
export type SheetField = { name: string; label: string; text: string; quotes: SheetQuote[] };
export type SheetInterpretation = { id: string; text: string; quote_ids: string[]; include: boolean };
export type SheetActivity = {
  days?: number;
  late_days?: number;
  drinks?: { name: string; meaning: string; count: number }[];
};

export type InfoSheet = {
  id: number;
  status: "draft" | "stamped";
  person_name: string;
  severity: number | null; // 困っている度合い(本人が選ぶ。AIは付けない)
  fields: SheetField[];
  interpretations: SheetInterpretation[]; // くまの読み取り(AIの推測)
  activity: SheetActivity;
  include_activity: boolean;
  include_suicidal: boolean | null; // null = まだ選んでいない
  made_by: "ai" | "pickup"; // pickup = AIにつながらず、発言を拾っただけ
  truncated: boolean;
  period_from: string | null;
  period_to: string | null;
  created_at: string;
  stamped_at: string | null;
} & CrisisInfo;

export type SheetEdit = {
  fields: Record<string, string>;
  person_name: string;
  severity: number | null;
  include_suicidal: boolean | null;
  include_activity: boolean;
  hidden_quotes: string[];
  included_interpretations: string[];
};

async function send(path: string, init?: RequestInit): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/sosuke/sheets/${path}`, {
      ...init,
      headers: { "Content-Type": "application/json" },
    });
  } catch {
    throw new Error("サーバーにつながりませんでした。");
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error ?? "うまくいきませんでした。少ししてからもう一度どうぞ。");
  }
  return res;
}

const withBody = (method: string, body: object = {}): RequestInit => ({
  method,
  body: JSON.stringify({ anon_id: getAnonId(), ...body }),
});

export const infoSheetApi = {
  list: async (): Promise<InfoSheet[]> =>
    (await (await send(`?anon_id=${encodeURIComponent(getAnonId())}`)).json()).sheets,
  create: async (days: number): Promise<InfoSheet> => (await send("", withBody("POST", { days }))).json(),
  update: async (id: number, edit: SheetEdit): Promise<InfoSheet> =>
    (await send(`${id}/`, withBody("PATCH", edit))).json(),
  stamp: async (id: number): Promise<InfoSheet> => (await send(`${id}/stamp/`, withBody("POST"))).json(),
  remove: async (id: number): Promise<void> => {
    await send(`${id}/`, withBody("DELETE"));
  },
  pdf: async (id: number): Promise<Blob> => (await send(`${id}/pdf/`, withBody("POST"))).blob(),
};
