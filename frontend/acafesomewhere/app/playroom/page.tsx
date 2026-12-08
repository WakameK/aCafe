import Link from "next/link";
import Header from "../../components/Header/Header";
import Footer from "../../components/Footer/Footer";
import ImageMap, { type MapSpot } from "../../components/ImageMap/ImageMap";
import styles from "./page.module.css";

// プレイコーナー(public/images/Playroom.jpg 1248x832)のクリック領域
const SPOTS: MapSpot[] = [
  {
    id: "shelf",
    href: "/atelier",
    label: "彩花のアトリエ",
    ariaLabel: "棚に並んだ造形物を見に、彩花のアトリエへ行く",
    points: "325,240 555,240 555,605 325,605",
    labelX: 440,
    labelY: 225,
  },
  {
    id: "sandplayTable",
    href: "/sandplay",
    label: "箱庭",
    ariaLabel: "奥の小さなテーブルで箱庭をつくる",
    points: "665,410 870,410 870,590 665,590",
    labelX: 768,
    labelY: 395,
  },
  {
    id: "treasureBox",
    href: "/profile",
    label: "あなたのこと",
    ariaLabel: "床の宝箱から、あなたのこと(マイページ)を見る",
    points: "5,650 242,650 242,827 5,827",
    labelX: 122,
    labelY: 635,
  },
];

export default function PlayroomPage() {
  return (
    <div className={styles.page}>
      <Header />
      <main>
        <section className={styles.intro}>
          <p className={styles.kicker}>PLAY CORNER</p>
          <h2>扉の奥の、<br />小さな遊び場。</h2>
          <p className={styles.description}>
            店の奥の扉を抜けると、少し秘密めいた小部屋が続いている。
            気になるものに手を伸ばしてみてください。
          </p>
        </section>

        <ImageMap
          id="playroom"
          src="/images/Playroom.jpg"
          alt="画材や造形物、本が並ぶ、店の奥のプレイコーナー"
          width={1248}
          height={832}
          spots={SPOTS}
          ariaLabel="プレイコーナー案内"
        />

        <p className={styles.back}>
          <Link href="/">← 店内に戻る</Link>
        </p>
      </main>
      <Footer />
    </div>
  );
}
