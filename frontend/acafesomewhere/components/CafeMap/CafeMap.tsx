import Image from "next/image";
import styles from "./CafeMap.module.css";

// 元画像 public/images/Cafe.png のピクセルサイズ
const IMG_W = 1536;
const IMG_H = 1024;

// クリックできない部分をどれくらい暗くするか(0〜1)
const DIM_OPACITY = 0.58;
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
    href: "/atelier",
    label: "アトリエ",
    ariaLabel: "奥のアトリエへ行く",
    points: "545,200 745,200 745,520 545,520",
    labelX: 645,
    labelY: 185,
  },
  {
    id: "sandplay",
    href: "/sandplay",
    label: "箱庭",
    ariaLabel: "本棚の箱庭で遊ぶ",
    points: "755,330 885,330 885,480 755,480",
    labelX: 820,
    labelY: 315,
  },
  {
    id: "tableLeft",
    href: "/desk",
    label: "窓辺の席",
    ariaLabel: "窓辺の席で誰かと話す",
    points: "240,400 520,400 520,620 240,620",
    labelX: 380,
    labelY: 385,
  },
  {
    id: "tableCenter",
    href: "/desk",
    label: "中央の席",
    ariaLabel: "中央のテーブルで誰かと話す",
    points: "430,700 720,615 1050,625 1150,700 1000,790 470,775",
    labelX: 790,
    labelY: 600,
  },
  {
    id: "tableRight",
    href: "/profile",
    label: "奥の席",
    ariaLabel: "奥の席で自分のことを整理する",
    points: "1165,440 1370,440 1370,660 1165,660",
    labelX: 1267,
    labelY: 425,
  },
  {
    id: "entranceBoard",
    href: "/about",
    label: "この店について",
    ariaLabel: "入口の黒板を見る",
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
