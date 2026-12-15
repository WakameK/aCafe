"use client";

import Link from "next/link";
import { useState } from "react";
import DrinkMenuList from "../../components/DrinkMenuList";
import type { Drink, DrinkOrder } from "../../lib/drinkApi";
import styles from "./page.module.css";
import type { DrinkActions } from "./useDrinkActions";

type Props = {
  order: DrinkOrder | null;
  actions: DrinkActions;
  disabled?: boolean; // マスターが返事を考えている間は押せないようにする
};

/**
 * チャットのすぐ下に出す、手元の一杯の様子(淹れている途中 / 出来上がり)。
 * 広い画面ではメニューは左の黒板(MenuBoard)に出すので、ここでは狭い画面のときだけ
 * 「メニューを見る」を出す(最初は閉じておき、チャットを押し下げないようにする)。
 */
export default function DrinkCounter({ order, actions, disabled }: Props) {
  const [menuOpen, setMenuOpen] = useState(false);
  const locked = actions.busy || !!disabled;
  const brewing = order?.status === "brewing";

  const orderFromList = async (drink: Drink, straw?: boolean) => {
    if (await actions.placeOrder(drink, straw)) setMenuOpen(false);
  };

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
          <button type="button" onClick={actions.wait} disabled={locked}>
            黙って待つ
          </button>
        </div>
      )}

      {order?.status === "served" && (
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
        </div>
      )}

      {/* 狭い画面だけ: 黒板の代わりの、たためるメニュー */}
      {!brewing && actions.menu && (
        <details
          className={`${styles.menuDetails} ${styles.narrowOnly}`}
          open={menuOpen}
          onToggle={(e) => setMenuOpen(e.currentTarget.open)}
        >
          <summary>{order ? "ほかのものを頼む" : "メニューを見る"}</summary>
          <DrinkMenuList menu={actions.menu} onOrder={orderFromList} disabled={locked} />
        </details>
      )}

      {/* 広い画面: メニューは左の黒板にある */}
      {!brewing && !order && <p className={`${styles.hint} ${styles.wideOnly}`}>← 左の黒板から、飲みものを頼めます。</p>}

      {actions.error && <p className={styles.drinkError}>{actions.error}</p>}
    </div>
  );
}
