import Image from "next/image";
import styles from "./CafeMap.module.css";

// 元画像 public/images/Cafe.png のピクセルサイズ
const IMG_W = 1536;
const IMG_H = 1024;

// クリックできない部分をどれくらい暗くするか(0〜1)
const DIM_OPACITY = 0.62;
// 明るい部分の縁のぼかし量(元画像のpx単位)
const EDGE_BLUR = 22;

type Spot = {
  id: string;
  href: string;
  label: string;
  ariaLabel: string;
  // 元画像(1536x1024)のピクセル座標。<area shape="poly" coords="..."> と同じ書き方
  points: string;
  // ラベルを出す位置(元画像のピクセル座標)
  labelX: number;
  labelY: number;
};

const SPOTS: Spot[] = [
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

export default function CafeMap() {
  return (
    <section className={styles.cafeMap} aria-label="店内案内">
      <Image
        src="/images/Cafe.png"
        alt="暖かな灯りに包まれた、くまの隠れ家の店内"
        fill
        preload
        sizes="100vw"
        className={styles.cafeImage}
      />

      {/* 画像と同じ座標系のSVGを重ねる。slice + 中央寄せで object-fit: cover と一致させる */}
      <svg
        className={styles.overlay}
        viewBox={`0 0 ${IMG_W} ${IMG_H}`}
        preserveAspectRatio="xMidYMid slice"
      >
        <defs>
          <filter
            id="cafe-spot-blur"
            filterUnits="userSpaceOnUse"
            x={0}
            y={0}
            width={IMG_W}
            height={IMG_H}
          >
            <feGaussianBlur stdDeviation={EDGE_BLUR} />
          </filter>
          <mask
            id="cafe-spot-mask"
            maskUnits="userSpaceOnUse"
            x={0}
            y={0}
            width={IMG_W}
            height={IMG_H}
          >
            {/* 白 = 暗くする / 黒 = 穴(明るいまま) */}
            <rect width={IMG_W} height={IMG_H} fill="white" />
            <g filter="url(#cafe-spot-blur)">
              {SPOTS.map((spot) => (
                <polygon key={spot.id} points={spot.points} fill="black" />
              ))}
            </g>
          </mask>
        </defs>

        {/* クリックできる場所以外を暗くする膜 */}
        <rect
          width={IMG_W}
          height={IMG_H}
          fill={`rgba(12, 8, 5, ${DIM_OPACITY})`}
          mask="url(#cafe-spot-mask)"
          pointerEvents="none"
        />

        {SPOTS.map((spot) => (
          <a
            key={spot.id}
            href={spot.href}
            aria-label={spot.ariaLabel}
            className={styles.spotLink}
          >
            <title>{spot.ariaLabel}</title>
            <polygon points={spot.points} className={styles.spot} />
            <text
              x={spot.labelX}
              y={spot.labelY}
              textAnchor="middle"
              className={styles.spotLabel}
            >
              {spot.label}
            </text>
          </a>
        ))}
      </svg>
    </section>
  );
}
