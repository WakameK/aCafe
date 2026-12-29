import styles from "./page.module.css";

const TOES = [
  { x: 15, y: 39, angle: -24 },
  { x: 31, y: 28, angle: -11 },
  { x: 50, y: 24, angle: 0 },
  { x: 69, y: 28, angle: 11 },
  { x: 85, y: 39, angle: 24 },
];

// クマの手形。形は PDF(backend/aCafe/sosuke/sheet_pdf.py の PawStamp)とそろえてある
export default function PawStamp({ animate }: { animate: boolean }) {
  return (
    <svg
      className={animate ? `${styles.paw} ${styles.pawPressed}` : styles.paw}
      viewBox="0 0 100 86"
      role="img"
      aria-label="クマの手形"
    >
      <path d="M16 66 C12 46 32 40 50 42 C68 40 88 46 84 66 C82 82 66 78 50 80 C34 78 18 82 16 66 Z" />
      {TOES.map((toe) => (
        <g key={toe.x} transform={`translate(${toe.x} ${toe.y}) rotate(${toe.angle})`}>
          <ellipse rx="7.2" ry="8.5" />
          <path d="M-2.2 -11 C-1.5 -15 -0.5 -18 0 -20 C0.5 -18 1.5 -15 2.2 -11 Z" />
        </g>
      ))}
    </svg>
  );
}
