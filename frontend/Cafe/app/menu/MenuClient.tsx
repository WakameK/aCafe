"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import DrinkMenuList from "../../components/DrinkMenuList";
import { drinkApi, type DrinkMenu } from "../../lib/drinkApi";
import styles from "./page.module.css";

export default function MenuClient() {
  const [menu, setMenu] = useState<DrinkMenu | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    drinkApi.menu().then(setMenu).catch(() => setError("メニューを取りに行けませんでした。"));
  }, []);

  return (
    <>
      <div className={styles.card}>
        <p>この店のドリンクには、それぞれ「頼むと伝わる気持ち」があります。</p>
        <p>
          頼んだ一杯は、焚火にいるほかのお客さんにも見えます。言葉にしなくても、今の気持ちをそっと伝えられます。
          注文は<Link href="/chat">カウンター</Link>で、マスターにどうぞ。
        </p>
      </div>
      {error && <p className={styles.error}>{error}</p>}
      {menu && <DrinkMenuList menu={menu} />}
    </>
  );
}
