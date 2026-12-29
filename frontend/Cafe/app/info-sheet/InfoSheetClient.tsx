"use client";

import { useEffect, useState } from "react";
import { infoSheetApi, type InfoSheet, type SheetEdit } from "../../lib/infoSheetApi";
import PawStamp from "./PawStamp";
import SheetEditor from "./SheetEditor";
import styles from "./page.module.css";

const PERIODS = [
  { days: 14, label: "この2週間" },
  { days: 30, label: "この1か月" },
  { days: 90, label: "この3か月" },
];

const isHttpUrl = (url: string) => /^https?:\/\//.test(url);
const day = (iso: string) => new Date(iso).toLocaleDateString("ja-JP");

export default function InfoSheetClient() {
  const [sheets, setSheets] = useState<InfoSheet[] | null>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [justStamped, setJustStamped] = useState(false);
  const [days, setDays] = useState(30);
  const [busy, setBusy] = useState<"" | "create" | "save" | "pdf">("");
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const sheet = sheets?.find((s) => s.id === openId) ?? null;

  useEffect(() => {
    infoSheetApi
      .list()
      .then(setSheets)
      .catch((e: Error) => {
        setSheets([]);
        setError(e.message);
      });
  }, []);

  const run = async (kind: typeof busy, job: () => Promise<void>) => {
    setBusy(kind);
    setError(null);
    setSaved(false);
    try {
      await job();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  const replace = (next: InfoSheet) => setSheets((prev) => (prev ?? []).map((s) => (s.id === next.id ? next : s)));

  const open = (target: InfoSheet | null) => {
    setOpenId(target?.id ?? null);
    setEditing(target?.status === "draft");
    setJustStamped(false);
    setError(null);
    setSaved(false);
  };

  const create = () =>
    run("create", async () => {
      const made = await infoSheetApi.create(days);
      setSheets((prev) => [made, ...(prev ?? [])]);
      open(made);
    });

  const save = (edit: SheetEdit) =>
    run("save", async () => {
      replace(await infoSheetApi.update(sheet!.id, edit));
      setSaved(true);
    });

  const stamp = (edit: SheetEdit) =>
    run("save", async () => {
      replace(await infoSheetApi.update(sheet!.id, edit));
      replace(await infoSheetApi.stamp(sheet!.id));
      setEditing(false);
      setJustStamped(true);
    });

  const remove = () => {
    if (!window.confirm("この情報提供書を捨てますか?元には戻せません。")) return;
    run("save", async () => {
      await infoSheetApi.remove(sheet!.id);
      setSheets((prev) => (prev ?? []).filter((s) => s.id !== sheet!.id));
      open(null);
    });
  };

  const download = () =>
    run("pdf", async () => {
      const url = URL.createObjectURL(await infoSheetApi.pdf(sheet!.id));
      const link = document.createElement("a");
      link.href = url;
      link.download = "くまの情報提供書.pdf";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 10_000);
    });

  if (sheets === null) return <p role="status">書類棚をのぞいています……</p>;

  return (
    <div className={styles.wrap}>
      {error && (
        <p className={styles.error} role="alert">
          {error}
        </p>
      )}

      {!sheet && (
        <>
          <section className={styles.card}>
            <p className={styles.lead}>
              カウンターでの会話から、診察で話したいことの下書きを作ります。できたものは、あなたが確認して直せます。
              だれかに勝手に送られることはありません。
            </p>
            <div className={styles.periods} role="group" aria-label="まとめる期間">
              {PERIODS.map((p) => (
                <button key={p.days} type="button" aria-pressed={days === p.days} onClick={() => setDays(p.days)}>
                  {p.label}
                </button>
              ))}
            </div>
            <button type="button" className={styles.primary} disabled={busy !== ""} onClick={create}>
              {busy === "create" ? "まとめています……" : "マスターにまとめてもらう"}
            </button>
            {busy === "create" && (
              <p className={styles.note} role="status">
                会話を読み返しています。数分かかることがあります。このままお待ちください。
              </p>
            )}
          </section>

          {sheets.length > 0 && (
            <section>
              <h3 className={styles.heading}>これまでの情報提供書</h3>
              <ul className={styles.list}>
                {sheets.map((s) => (
                  <li key={s.id}>
                    <button type="button" disabled={busy !== ""} onClick={() => open(s)}>
                      <span>{day(s.created_at)}</span>
                      <span>{s.status === "stamped" ? "🐾 手形あり" : "下書き"}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      {sheet && (
        <>
          <div className={styles.toolbar}>
            <button type="button" className={styles.link} disabled={busy !== ""} onClick={() => open(null)}>
              ← 一覧にもどる
            </button>
            <button type="button" className={styles.link} disabled={busy !== ""} onClick={remove}>
              捨てる
            </button>
          </div>

          {sheet.crisis && sheet.resources && (
            <aside className={styles.crisis} aria-label="相談窓口のご案内">
              <h3>ひとりで抱えこまないでください</h3>
              <p>{sheet.crisis_message}</p>
              <ul>
                {sheet.resources.map((r) => (
                  <li key={r.name}>
                    {r.url && isHttpUrl(r.url) ? (
                      <a href={r.url} target="_blank" rel="noopener noreferrer">
                        {r.name}
                      </a>
                    ) : (
                      <span>{r.name}</span>
                    )}
                    {r.tel && <a href={`tel:${r.tel.replace(/-/g, "")}`}>📞 {r.tel}</a>}
                    {r.description && <small>{r.description}</small>}
                  </li>
                ))}
              </ul>
            </aside>
          )}

          {editing ? (
            <SheetEditor key={sheet.id} sheet={sheet} busy={busy !== ""} onSave={save} onStamp={stamp} />
          ) : (
            <section className={styles.stamped}>
              <PawStamp animate={justStamped} />
              <p>
                {sheet.stamped_at && day(sheet.stamped_at)} に、あなたが確認した印の手形を押しました。
                <br />
                PDFを保存して、診察のときに見せてください。
              </p>
              <div className={styles.actions}>
                <button type="button" className={styles.primary} disabled={busy !== ""} onClick={download}>
                  {busy === "pdf" ? "用意しています……" : "PDFを保存する"}
                </button>
                <button type="button" className={styles.secondary} disabled={busy !== ""} onClick={() => setEditing(true)}>
                  書き直す
                </button>
              </div>
            </section>
          )}
          {saved && <p role="status">保存しました。</p>}
        </>
      )}
    </div>
  );
}
