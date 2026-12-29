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
 * 広い画面ではメニューは左の黒板(MenuBoard)に出すので、ここでは狭い画面のときだけメニューを出す。
 * まだ何も頼んでいないときは開いておき(まず一杯頼んでから話す)、頼んだあとは閉じておく。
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

      {/* まず一杯頼んでから話す。広い画面ではメニューは左の黒板にある */}
      {!brewing && !order && (
        <p className={styles.orderFirst}>
          <span className={styles.wideOnly}>← まずは左の黒板から、一杯どうぞ。</span>
          <span className={styles.narrowOnly}>まずは下のメニューから、一杯どうぞ。</span>
          淹れているあいだに、マスターが話を聞いてくれます。
        </p>
      )}

      {/* 狭い画面だけ: 黒板の代わりの、たためるメニュー */}
      {!brewing && actions.menu && (
        <details
          className={`${styles.menuDetails} ${styles.narrowOnly}`}
          open={menuOpen || !order}
          onToggle={(e) => setMenuOpen(e.currentTarget.open)}
        >
          <summary>{order ? "ほかのものを頼む" : "メニュー"}</summary>
          <DrinkMenuList menu={actions.menu} onOrder={orderFromList} disabled={locked} />
        </details>
      )}

      {actions.error && <p className={styles.drinkError}>{actions.error}</p>}
    </div>
  );
}
