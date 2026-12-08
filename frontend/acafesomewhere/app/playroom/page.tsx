import Link from "next/link";
import CafeShell from "../../components/CafeShell";
import styles from "./page.module.css";

const corners = [
  {
    href: "/atelier",
    title: "彩花のアトリエ",
    text: "誰かの気持ちから生まれた造形物が並んでいる。持って帰るのも、壊すのも自由。",
  },
  {
    href: "/sandplay",
    title: "箱庭",
    text: "砂とミニチュアで、ことばにならない気持ちを置いてみる。",
  },
  {
    href: "/bonfire",
    title: "焚火",
    text: "火を囲んで、誰かと、ときどきAIたちと、ぽつぽつ話す。",
  },
];

export default function PlayroomPage() {
  return (
    <CafeShell
      title="プレイコーナー"
      description="店の奥の扉を抜けると、少し秘密めいた小部屋が続いている。"
    >
      <ul className={styles.corners}>
        {corners.map((corner) => (
          <li key={corner.href}>
            <Link href={corner.href} className={styles.card}>
              <span className={styles.cardTitle}>{corner.title}</span>
              <span className={styles.cardText}>{corner.text}</span>
            </Link>
          </li>
        ))}
      </ul>
      <p className={styles.back}>
        <Link href="/">← 店内に戻る</Link>
      </p>
    </CafeShell>
  );
}
