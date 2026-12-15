"use client";

import { useEffect, useState } from "react";
import { drinkApi, type CrisisInfo, type Drink, type DrinkMenu, type DrinkOrder } from "../../lib/drinkApi";

// 頼んだ・待ったときのマスターのひとことと、新しい注文の状態を受け取る
export type DrinkUpdate = (lines: string[], order: DrinkOrder, crisis?: CrisisInfo) => void;

export type DrinkActions = {
  menu: DrinkMenu | null;
  busy: boolean;
  error: string | null;
  placeOrder: (drink: Drink, straw?: boolean) => Promise<boolean>;
  wait: () => Promise<void>;
};

/**
 * カウンターのドリンクまわり(メニュー・注文・黙って待つ)。
 * 左の黒板(MenuBoard)と、チャット下の注文状況(DrinkCounter)の両方から同じ状態を使う。
 */
export function useDrinkActions(onUpdate: DrinkUpdate): DrinkActions {
  const [menu, setMenu] = useState<DrinkMenu | null>(null);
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
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "注文できませんでした。");
      return false;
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

  return { menu, busy, error, placeOrder, wait };
}
