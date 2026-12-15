"use client";

import type { DrinkOrder } from "../../lib/drinkApi";
import styles from "./MenuBoard.module.css";
import type { DrinkActions } from "./useDrinkActions";

type Props = {
  order: DrinkOrder | null;
  actions: DrinkActions;
  disabled?: boolean;
};

// 工程の数を「話せる長さ」のめやすとして見せる(DrinkMenuList と同じ言い方)
function talkLength(steps: number): string {
  if (steps === 0) return "すぐ";
  if (steps <= 2) return "ひとことふたこと";
  return "ゆっくり";
}

/**
 * カウンターの左の壁に掛かった、チョークで書いたメニューの黒板。
 * 広い画面(CafeShell の aside)でだけ見える。狭い画面では DrinkCounter のたためるメニューを使う。
 */
export default function MenuBoard({ order, actions, disabled }: Props) {
  const brewing = order?.status === "brewing";
  const locked = actions.busy || !!disabled || brewing;
  const menu = actions.menu;

  return (
    <div className={styles.wrap}>
      {/* 壁の釘から吊るした紐 */}
      <svg className={styles.hanger} viewBox="0 0 100 26" preserveAspectRatio="none" aria-hidden="true">
        <polyline points="12,26 50,4 88,26" fill="none" stroke="#b9a07a" strokeWidth="1.5" />
        <circle cx="50" cy="4" r="3" fill="#8d7b68" />
      </svg>
      <div className={styles.board}>
        <p className={styles.title}>MENU</p>
        <p className={styles.subtitle}>― 今日の一杯 ―</p>

        {brewing && order && <p className={styles.notice}>いま「{order.drink.name}」を淹れています</p>}
        {!menu && !actions.error && <p className={styles.notice}>チョークで書いているところ……</p>}
        {actions.error && <p className={styles.notice}>{actions.error}</p>}

        {menu && (
          <ul className={styles.list}>
            {menu.drinks.map((d) => {
              const current = order?.drink.id === d.id;
              return (
                <li key={d.id} className={`${styles.item} ${current ? styles.current : ""}`}>
                  <span className={styles.name}>{d.name}</span>
                  {d.meaning && <p className={styles.meaning}>「{d.meaning}」</p>}
                  {d.flavor && <p className={styles.flavor}>{d.flavor}</p>}
                  <div className={styles.foot}>
                    <span className={styles.length}>{talkLength(d.steps)}</span>
                    <span className={styles.dots} aria-hidden="true" />
                    <button
                      type="button"
                      className={styles.order}
                      disabled={locked}
                      onClick={() => actions.placeOrder(d)}
                    >
                      {current && order?.status === "served" ? "もう一杯" : "これをください"}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}

        {menu && menu.secret.length > 0 && (
          <details className={styles.secret}>
            <summary>メニューの裏</summary>
            {menu.secret.map((d) => (
              <div key={d.id} className={styles.secretItem}>
                <p className={styles.name}>{d.name}</p>
                <p className={styles.flavor}>{d.flavor}</p>
                {d.note && <p className={styles.note}>―― {d.note}</p>}
                {d.straw_choices && (
                  <div className={styles.straw}>
                    <button type="button" disabled={locked} onClick={() => actions.placeOrder(d, true)}>
                      {d.straw_choices.with}
                    </button>
                    <button type="button" disabled={locked} onClick={() => actions.placeOrder(d, false)}>
                      {d.straw_choices.without}
                    </button>
                  </div>
                )}
              </div>
            ))}
          </details>
        )}

        <p className={styles.footnote}>話す長さは、淹れる手間のめやすです</p>
      </div>
    </div>
  );
}
