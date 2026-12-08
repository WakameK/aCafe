import Image from "next/image";
import type { CSSProperties, ReactNode } from "react";
import styles from "./ImageMap.module.css";

export type MapSpot = {
  id: string;
  href: string;
  label: string;
  ariaLabel: string;
  // 元画像のピクセル座標。"x1,y1 x2,y2 x3,y3 ..." の形で多角形の頂点を書く
  points: string;
  // ホバー時のラベル位置(元画像のピクセル座標)
  labelX: number;
  labelY: number;
};

type ImageMapProps = {
  // ページ内で重ならない名前(SVGのマスクIDに使う)
  id: string;
  src: string;
  alt: string;
  // 元画像のピクセルサイズ
  width: number;
  height: number;
  spots: MapSpot[];
  ariaLabel: string;
  // クリックできない部分をどれくらい暗くするか(0〜1)
  dimOpacity?: number;
  // 明るい部分の縁のぼかし量(元画像のpx単位)
  edgeBlur?: number;
  // 画像の上に重ねて置きたいもの(「戻る」ボタンなど)。位置は呼び出し側で absolute 指定する
  children?: ReactNode;
};

// 画像を画面の端から端まで表示し、クリックできる場所以外を暗くする画像マップ
export default function ImageMap({
  id,
  src,
  alt,
  width,
  height,
  spots,
  ariaLabel,
  dimOpacity = 0.4,
  edgeBlur = 22,
  children,
}: ImageMapProps) {
  const blurId = `${id}-blur`;
  const maskId = `${id}-mask`;

  return (
    <section
      className={styles.map}
      style={{ "--map-aspect": `${width} / ${height}`, "--map-ratio": width / height } as CSSProperties}
      aria-label={ariaLabel}
    >
      <Image src={src} alt={alt} fill preload sizes="100vw" className={styles.image} />

      {/* 画像と同じ座標系のSVGを重ねる。slice + 中央寄せで object-fit: cover と一致させる */}
      <svg
        className={styles.overlay}
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="xMidYMid slice"
      >
        <defs>
          <filter id={blurId} filterUnits="userSpaceOnUse" x={0} y={0} width={width} height={height}>
            <feGaussianBlur stdDeviation={edgeBlur} />
          </filter>
          <mask id={maskId} maskUnits="userSpaceOnUse" x={0} y={0} width={width} height={height}>
            {/* 白 = 暗くする / 黒 = 穴(明るいまま) */}
            <rect width={width} height={height} fill="white" />
            <g filter={`url(#${blurId})`}>
              {spots.map((spot) => (
                <polygon key={spot.id} points={spot.points} fill="black" />
              ))}
            </g>
          </mask>
        </defs>

        {/* クリックできる場所以外を暗くする膜 */}
        <rect
          width={width}
          height={height}
          fill={`rgba(12, 8, 5, ${dimOpacity})`}
          mask={`url(#${maskId})`}
          pointerEvents="none"
        />

        {spots.map((spot) => (
          <a key={spot.id} href={spot.href} aria-label={spot.ariaLabel} className={styles.spotLink}>
            <title>{spot.ariaLabel}</title>
            <polygon points={spot.points} className={styles.spot} />
            <text x={spot.labelX} y={spot.labelY} textAnchor="middle" className={styles.spotLabel}>
              {spot.label}
            </text>
          </a>
        ))}
      </svg>

      {children}
    </section>
  );
}
