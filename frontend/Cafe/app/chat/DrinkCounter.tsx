"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import DrinkMenuList from "../../components/DrinkMenuList";
import { drinkApi, type CrisisInfo, type Drink, type DrinkMenu, type DrinkOrder } from "../../lib/drinkApi";
import styles from "./page.module.css";

type Props = {
  order: DrinkOrder | null;
  // 頼んだ・待ったときのマスターのひとことと、新しい注文の状態を親(ChatClient)に渡す
  onUpdate: (lines: string[], order: DrinkOrder, crisis?: CrisisInfo) => void;
  disabled?: boolean; // マスターが返事を考えている間は押せないようにする
};

export default function DrinkCounter({ order, onUpdate, disabled }: Props) {
  const [menu, setMenu] = useState<DrinkMenu | null>(null);
  const [showMenu, setShowMenu] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    drinkApi.menu().then(setMenu).catch(() => setError("メニューを取りに行けませんでした。"));
  }, []);

  const placeOrder = async (drink: Drink, straw?: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const data = await drinkApi.order(drink.id, straw);
      onUpdate([data.line], data.order, data);
      setShowMenu(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "注文できませんでした。");
    } finally {
      setBusy(false);
    }
  };

  const wait = async () => {
    setBusy(true);
    setError(null);
    try {
      const data = await drinkApi.wait();
      onUpdate(data.lines, data.order);
    } catch (e) {
      setError(e instanceof Error ? e.message : "うまくいきませんでした。");
    } finally {
      setBusy(false);
    }
  };

  const locked = busy || !!disabled;
  const brewing = order?.status === "brewing";

  return (
    <div className={styles.drinkCounter}>
      {brewing && order && (
        <div className={styles.brewing}>
          <p>
            マスターが「{order.drink.name}」を淹れています……<strong>{order.step_name}</strong>
            <span className={styles.stepCount}>
              ({order.step + 1}/{order.steps.length})
            </span>
          </p>
          <p className={styles.hint}>話しかけても、黙って待っていても、少しずつ出来上がります。</p>
          <button type="button" onClick={wait} disabled={locked}>
            黙って待つ
          </button>
        </div>
      )}

      {order?.status === "served" && !showMenu && (
        <div className={styles.served}>
          {order.secret ? (
            // 裏メニューは焚火へ送り出さない。本人が席を立つまで、マスターはここにいる
            <p>グラスの中で、氷が鳴っている。</p>
          ) : (
            <p>
              手元に「{order.drink.name}」があります。
              {order.can_offer && (
                <>
                  {" "}
                  <Link href="/desk">焚火へ持っていく</Link>
                </>
              )}
            </p>
          )}
          <button type="button" className={styles.linkButton} onClick={() => setShowMenu(true)}>
            ほかのものを頼む
          </button>
        </div>
      )}

      {(!order || showMenu) && !brewing && menu && (
        <details className={styles.menuDetails} open>
          <summary>メニューを見る</summary>
          <DrinkMenuList menu={menu} onOrder={placeOrder} disabled={locked} />
          {order && (
            <button type="button" className={styles.linkButton} onClick={() => setShowMenu(false)}>
              やっぱりいい
            </button>
          )}
        </details>
      )}

      {error && <p className={styles.drinkError}>{error}</p>}
    </div>
  );
}
