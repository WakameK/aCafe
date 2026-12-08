// 配置先: components/cafe/CafeHome.tsx
// 店内のベース画面。画面の端から端まで店内を表示し、各場所をクリックするとページへ遷移する
// クリックできる場所以外は暗くして、押せる場所が自然に目に入るようにしている

import ImageMap, { type MapSpot } from "@/components/ImageMap/ImageMap";

// 店内(public/images/cafe/cafe_base.png 1536x1024)のクリック領域
// 座標は元画像のピクセル単位。"左上x,左上y 右上x,右上y 右下x,右下y 左下x,左下y"
const SPOTS: MapSpot[] = [
  {
    id: "counter",
    href: "/chat",
    label: "カフェのマスターと話す",
    ariaLabel: "カフェのマスターと話す",
    points: "1050,230 1340,230 1340,410 1050,410",
    labelX: 1195,
    labelY: 215,
  },
  {
    id: "backDoor",
    href: "/playroom",
    label: "プレイコーナー",
    ariaLabel: "奥の部屋(プレイコーナー)へ行く",
    points: "545,200 745,200 745,520 545,520",
    labelX: 645,
    labelY: 185,
  },
  {
    id: "tableWindow",
    href: "/desk",
    label: "窓辺の席で誰かと話す",
    ariaLabel: "窓辺の席で誰かと話す",
    points: "220,380 500,380 500,600 445,600 445,545 220,545",
    labelX: 360,
    labelY: 365,
  },
  {
    id: "tableBack",
    href: "/desk",
    label: "奥のテーブルで誰かと話す",
    ariaLabel: "奥のテーブルで誰かと話す",
    points: "710,465 1055,465 1055,590 710,590",
    labelX: 882,
    labelY: 450,
  },
  {
    id: "tableCenter",
    href: "/desk",
    label: "中央のテーブルで誰かと話す",
    ariaLabel: "中央のテーブルで誰かと話す",
    points: "430,700 720,615 1050,625 1150,700 1000,790 470,775",
    labelX: 790,
    labelY: 830,
  },
  {
    id: "box",
    href: "/profile",
    label: "あなたのこと",
    ariaLabel: "看板の横の箱から、あなたのことを整理する",
    points: "340,550 445,550 445,680 340,680",
    labelX: 392,
    labelY: 710,
  },
  {
    id: "entranceBoard",
    href: "/about",
    label: "この店について",
    ariaLabel: "入口の看板を見る",
    points: "25,575 245,560 275,950 60,975",
    labelX: 150,
    labelY: 545,
  },
];

export default function CafeHome() {
  return (
    <ImageMap
      id="cafe"
      src="/images/cafe/cafe_base.png"
      alt="くまの隠れ家店内"
      width={1536}
      height={1024}
      spots={SPOTS}
      ariaLabel="店内案内"
    />
  );
}
