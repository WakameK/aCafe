import Header from "../components/Header/Header";
import Footer from "../components/Footer/Footer";
import CafeMap from "../components/CafeMap/CafeMap";
import styles from "./page.module.css";

export default function Home() {
  return (
    <div className={styles.page}>
      <Header />
      <main>
        <section className={styles.intro}>
          <p className={styles.kicker}>WELCOME HOME</p>
          <h2>灯りの向こうに、<br />あなたの席があります。</h2>
          <p className={styles.description}>
            静かな音楽とコーヒーの香りが漂う、くまの隠れ家へようこそ。
            店内を眺めながら、気になる場所を選んでください。
          </p>
        </section>

        {/* 画面の端から端までの店内マップ */}
        <CafeMap />
      </main>
      <Footer />
    </div>
  );
}
