"use client";

import type { Drink, DrinkMenu } from "../lib/drinkApi";
import styles from "./DrinkMenuList.module.css";

type Props = {
  menu: DrinkMenu;
  // 渡したときだけ「頼む」ボタンが出る(メニューページでは眺めるだけ)
  onOrder?: (drink: Drink, straw?: boolean) => void;
  disabled?: boolean;
};

// 工程の数を「話せる長さ」のめやすとして見せる
function talkLength(steps: number): string {
  if (steps === 0) return "すぐ出てきます";
  if (steps <= 2) return "ひとことふたこと";
  return "ゆっくり話せます";
}

export default function DrinkMenuList({ menu, onOrder, disabled }: Props) {
  return (
    <div className={styles.menu}>
      <ul className={styles.list}>
        {menu.drinks.map((d) => (
          <li key={d.id} className={styles.item}>
            <div className={styles.head}>
              <span className={styles.name}>{d.name}</span>
              <span className={styles.length}>{talkLength(d.steps)}</span>
            </div>
            <p className={styles.meaning}>「{d.meaning}」</p>
            <p className={styles.flavor}>{d.flavor}</p>
            {onOrder && (
              <button type="button" className={styles.orderButton} disabled={disabled} onClick={() => onOrder(d)}>
                これをください
              </button>
            )}
          </li>
        ))}
      </ul>

      {menu.secret.length > 0 && (
        <details className={styles.secret}>
          <summary className={styles.secretSummary}>メニューの裏</summary>
          {menu.secret.map((d) => (
            <div key={d.id} className={styles.secretItem}>
              <p className={styles.name}>{d.name}</p>
              <p className={styles.flavor}>{d.flavor}</p>
              {d.note && <p className={styles.note}>―― {d.note}</p>}
              {onOrder && d.straw_choices && (
                <div className={styles.strawChoices}>
                  <button type="button" disabled={disabled} onClick={() => onOrder(d, true)}>
                    {d.straw_choices.with}
                  </button>
                  <button type="button" disabled={disabled} onClick={() => onOrder(d, false)}>
                    {d.straw_choices.without}
                  </button>
                </div>
              )}
            </div>
          ))}
        </details>
      )}
    </div>
  );
}
