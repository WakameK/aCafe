"use client";

import { useCallback, useSyncExternalStore } from "react";

// カウンターの開発用表示(頭の中・採点欄)を出すかどうか。ブラウザに覚えておく
const STORAGE_KEY = "acafe_show_sosuke_dev";
const listeners = new Set<() => void>();
// localStorage が使えない環境(プライベートモードなど)用の控え
let memoryValue = false;

function subscribe(callback: () => void) {
  listeners.add(callback);
  window.addEventListener("storage", callback);
  return () => {
    listeners.delete(callback);
    window.removeEventListener("storage", callback);
  };
}

function getSnapshot(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return memoryValue;
  }
}

function getServerSnapshot(): boolean {
  return false;
}

export function useSosukeDevToggle(): [boolean, () => void] {
  const shown = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);

  const toggle = useCallback(() => {
    const next = !getSnapshot();
    memoryValue = next;
    try {
      localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
    } catch {
      // 保存できなくても、このタブの中では切り替わる
    }
    listeners.forEach((listener) => listener());
  }, []);

  return [shown, toggle];
}
