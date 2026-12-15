import type { ReactNode } from "react";
import styles from "./CafeShell.module.css";

type CafeShellProps = {
  title: string;
  description?: string;
  children: ReactNode;
  // 広い画面のときだけ、パネルの左に並べて出すもの(カウンターの黒板メニューなど)。
  // 狭い画面では表示しないので、同じ機能をパネルの中にも用意しておくこと。
  aside?: ReactNode;
};

export default function CafeShell({ title, description, children, aside }: CafeShellProps) {
  return (
    <div className={styles.page}>
      <main className={aside ? `${styles.main} ${styles.withAside}` : styles.main}>
        {aside ? <aside className={styles.aside}>{aside}</aside> : null}
        <section className={styles.panel}>
          <h2>{title}</h2>
          {description ? <p className={styles.description}>{description}</p> : null}
          {children}
        </section>
      </main>
    </div>
  );
}
