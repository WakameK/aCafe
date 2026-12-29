import type { MarimoMood } from "./marimoStore";

type MarimoBodyProps = {
  mood: MarimoMood;
  size: number;
};

// マリモの見た目(SVG)。水の膜 → もふもふの体 → 目とほっぺ の順に重ねている。
// 表情は目とほっぺだけ。気持ちは主に「高さ」と「ふくらみ」で伝える。
export default function MarimoBody({ mood, size }: MarimoBodyProps) {
  const showCheeks = mood === "happy" || mood === "petted" || mood === "lit" || mood === "idle";
  const cheekColor = mood === "petted" || mood === "happy" ? "#E9A89A" : "#EDB8AC";

  return (
    <svg
      width={size}
      height={size}
      viewBox="-80 -80 160 160"
      aria-hidden="true"
      focusable="false"
      style={{ overflow: "visible", display: "block" }}
    >
      {/* 撫でられたときは毛がふわっと立つ */}
      {mood === "petted" ? (
        <circle r="56" fill="none" stroke="#3F7A2E" strokeWidth="7" strokeDasharray="1.5 4" />
      ) : null}

      {/* 水の膜 */}
      <circle r="64" fill="#D6EEF5" fillOpacity="0.45" stroke="#8CC4D8" strokeWidth="1.5" />
      <path
        d="M-42 -36 A56 56 0 0 1 -12 -58"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth="4"
        strokeLinecap="round"
        opacity="0.85"
      />

      {/* もふもふの体 */}
      <circle r="48" fill="#5E9B45" />
      <circle r="48" fill="none" stroke="#3F7A2E" strokeWidth="9" strokeDasharray="2 3" />
      <circle r="34" fill="none" stroke="#7DB55E" strokeWidth="5" strokeDasharray="1.5 4" />
      <circle r="20" fill="none" stroke="#7DB55E" strokeWidth="4" strokeDasharray="1.5 4" />

      {/* 光をもらうと明るい緑になる */}
      {mood === "lit" ? <circle r="44" fill="#A8DA7E" opacity="0.4" /> : null}

      {showCheeks ? (
        <>
          <ellipse cx="-27" cy="12" rx="8" ry="5" fill={cheekColor} opacity="0.9" />
          <ellipse cx="27" cy="12" rx="8" ry="5" fill={cheekColor} opacity="0.9" />
        </>
      ) : null}

      <Eyes mood={mood} />

      {/* 光をもらったときのきらきら */}
      {mood === "lit" ? (
        <g fill="#F2C94C">
          <circle cx="-66" cy="-38" r="4" />
          <circle cx="68" cy="-28" r="5" />
          <circle cx="-56" cy="48" r="3" />
          <circle cx="60" cy="46" r="3.5" />
          <circle cx="0" cy="-76" r="5" />
        </g>
      ) : null}

      {/* うとうとしているときの寝息の泡 */}
      {mood === "sleep" ? (
        <g fill="none" stroke="#8CC4D8" strokeWidth="2.5">
          <circle cx="58" cy="-50" r="6" />
          <circle cx="74" cy="-70" r="9" />
        </g>
      ) : null}
    </svg>
  );
}

function Eyes({ mood }: { mood: MarimoMood }) {
  const eyeColor = "#1F3318";

  switch (mood) {
    case "happy":
      // ^ ^
      return (
        <g fill="none" stroke={eyeColor} strokeWidth="4.5" strokeLinecap="round">
          <path d="M-21 -1 Q-15 -11 -9 -1" />
          <path d="M9 -1 Q15 -11 21 -1" />
        </g>
      );
    case "petted":
      // 目を細める
      return (
        <g fill="none" stroke={eyeColor} strokeWidth="4.5" strokeLinecap="round">
          <path d="M-22 -2 Q-15 3 -8 -2" />
          <path d="M8 -2 Q15 3 22 -2" />
        </g>
      );
    case "sleep":
      // 閉じた目
      return (
        <g fill="none" stroke={eyeColor} strokeWidth="4" strokeLinecap="round">
          <path d="M-22 0 Q-15 6 -8 0" />
          <path d="M8 0 Q15 6 22 0" />
        </g>
      );
    case "waiting":
      // 上を見上げて待ってる(責める顔にはしない)
      return <DotEyes cy={-12} highlightDy={-2} color={eyeColor} />;
    case "nestle":
      // 少し伏し目で、静かにそばにいる
      return <DotEyes cy={2} r={4.5} highlightDy={-1.5} color={eyeColor} />;
    case "gaze":
      // よそ見。左上(窓のほう)をぼんやり眺めている
      return <DotEyes cy={-8} dx={-7} r={4.5} highlightDy={-1.5} color={eyeColor} />;
    case "lit":
    case "idle":
    default:
      return <DotEyes cy={-3} color={eyeColor} />;
  }
}

function DotEyes({
  cy,
  dx = 0,
  r = 5.5,
  highlightDy = -1.5,
  color,
}: {
  cy: number;
  dx?: number;
  r?: number;
  highlightDy?: number;
  color: string;
}) {
  return (
    <g>
      <circle cx={-15 + dx} cy={cy} r={r} fill={color} />
      <circle cx={15 + dx} cy={cy} r={r} fill={color} />
      <circle cx={-13.5 + dx} cy={cy + highlightDy} r="1.8" fill="#FFFFFF" />
      <circle cx={16.5 + dx} cy={cy + highlightDy} r="1.8" fill="#FFFFFF" />
    </g>
  );
}
