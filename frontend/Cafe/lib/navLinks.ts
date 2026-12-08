// ヘッダーとフッターのメニューで使うリスト。
// ページを増やしたらここに1行足すだけでOK。
// (トップ画像・プレイコーナー画像のクリック範囲は components/cafe/CafeHome.tsx と app/playroom/page.tsx の SPOTS で指定)
export type NavLink = {
  href: string;
  label: string;
  // 旧トップ画像(CafeScene)用のクリック範囲(画像に対する % 指定)。今のトップ画面では使っていない
  spot?: { x: number; y: number; w: number; h: number };
};

export const navLinks: NavLink[] = [
  { href: "/about", label: "このお店について" },
  { href: "/chat", label: "カフェのマスターと話す" },
  { href: "/desk", label: "焚火にあたる" },
  { href: "/playroom", label: "プレイコーナー" },
  { href: "/atelier", label: "彩花のアトリエ" },
  { href: "/sandplay", label: "箱庭" },
  { href: "/profile", label: "あなたの事" },
  { href: "/login", label: "合言葉(登録とログイン)" },
];
