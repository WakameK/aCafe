"use client";

import { useState } from "react";
import {
  MAX_FIELD_TEXT,
  MAX_PERSON_NAME,
  SUICIDAL_FIELD,
  type InfoSheet,
  type SheetEdit,
  type SheetField,
} from "../../lib/infoSheetApi";
import styles from "./page.module.css";

const SEVERITIES = [
  { value: 1, label: "少し" },
  { value: 2, label: "まあまあ" },
  { value: 3, label: "けっこう" },
  { value: 4, label: "かなり" },
  { value: 5, label: "とても" },
];

const shortDate = (iso: string) => {
  const [, month, day] = iso.split("-");
  return `${Number(month)}/${Number(day)}`;
};

function toEdit(sheet: InfoSheet): SheetEdit {
  return {
    fields: Object.fromEntries(sheet.fields.map((f) => [f.name, f.text])),
    person_name: sheet.person_name,
    severity: sheet.severity,
    include_suicidal: sheet.include_suicidal,
    include_activity: sheet.include_activity,
    hidden_quotes: sheet.fields.flatMap((f) => f.quotes.filter((q) => q.hidden).map((q) => q.id)),
    included_interpretations: sheet.interpretations.filter((i) => i.include).map((i) => i.id),
  };
}

const toggle = (list: string[], id: string) =>
  list.includes(id) ? list.filter((v) => v !== id) : [...list, id];

type Props = {
  sheet: InfoSheet;
  busy: boolean;
  onSave: (edit: SheetEdit) => void;
  onStamp: (edit: SheetEdit) => void;
};

export default function SheetEditor({ sheet, busy, onSave, onStamp }: Props) {
  const [edit, setEdit] = useState<SheetEdit>(() => toEdit(sheet));
  const patch = (changes: Partial<SheetEdit>) => setEdit((prev) => ({ ...prev, ...changes }));

  const quoteText = new Map(sheet.fields.flatMap((f) => f.quotes.map((q) => [q.id, q.text] as const)));
  const filled = sheet.fields.filter((f) => f.text || f.name === "mainComplaint");
  const empty = sheet.fields.filter((f) => !filled.includes(f));
  const mustChoose = edit.fields[SUICIDAL_FIELD].trim() !== "" && edit.include_suicidal === null;

  const renderField = (f: SheetField) => {
    // 本文が発言そのままのとき(AIがまとめなかったとき)は、下に同じ言葉を並べない
    const quotes = f.quotes.filter((q) => !edit.fields[f.name].includes(q.text));
    return (
      <div key={f.name} className={styles.fieldBlock}>
        <label className={styles.fieldLabel}>
          <span>{f.label}</span>
          <textarea
            rows={f.name === "mainComplaint" ? 3 : 2}
            maxLength={MAX_FIELD_TEXT}
            value={edit.fields[f.name]}
            onChange={(e) => patch({ fields: { ...edit.fields, [f.name]: e.target.value } })}
          />
        </label>
        {quotes.length > 0 && (
          <ul className={styles.quotes} aria-label={`「${f.label}」のもとになった言葉`}>
            {quotes.map((q) => (
              <li key={q.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={!edit.hidden_quotes.includes(q.id)}
                    onChange={() => patch({ hidden_quotes: toggle(edit.hidden_quotes, q.id) })}
                  />
                  <span>
                    {shortDate(q.date)}「{q.text}」
                  </span>
                </label>
              </li>
            ))}
          </ul>
        )}
        {f.name === SUICIDAL_FIELD && (
          <fieldset className={styles.choice}>
            <legend>この気持ちを、先生に伝えますか?</legend>
            <label>
              <input
                type="radio"
                name="include_suicidal"
                checked={edit.include_suicidal === true}
                onChange={() => patch({ include_suicidal: true })}
              />
              メモに載せる
            </label>
            <label>
              <input
                type="radio"
                name="include_suicidal"
                checked={edit.include_suicidal === false}
                onChange={() => patch({ include_suicidal: false })}
              />
              今回は載せない
            </label>
            <p>どちらを選んでも大丈夫です。載せない場合は、この欄ごとPDFに出ません。</p>
          </fieldset>
        )}
      </div>
    );
  };

  const activity = sheet.activity;

  return (
    <div className={styles.editor}>
      <p className={styles.lead}>
        違うところは直して、伝えたくないところは消してください。チェックを外した言葉はPDFに載りません。
      </p>
      {sheet.made_by === "pickup" && (
        <p className={styles.note}>今はAIでまとめられなかったので、あなたの言葉をそのまま並べました。</p>
      )}
      {sheet.truncated && (
        <p className={styles.note}>会話がたくさんあったので、新しいものから読める分だけまとめました。</p>
      )}

      {filled.map(renderField)}

      {empty.length > 0 && (
        <details className={styles.more}>
          <summary>ほかのことも書き足す(書かなくても大丈夫です)</summary>
          {empty.map(renderField)}
        </details>
      )}

      {sheet.interpretations.length > 0 && (
        <section className={styles.bear}>
          <h3>くまの読み取り</h3>
          <p>AIの推測なので、違っているかもしれません。先生に伝えたいものだけ選んでください。</p>
          <ul>
            {sheet.interpretations.map((i) => (
              <li key={i.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={edit.included_interpretations.includes(i.id)}
                    onChange={() => patch({ included_interpretations: toggle(edit.included_interpretations, i.id) })}
                  />
                  <span>
                    {i.text}
                    <small>もとの言葉: {i.quote_ids.map((id) => `「${quoteText.get(id) ?? ""}」`).join(" ")}</small>
                  </span>
                </label>
              </li>
            ))}
          </ul>
        </section>
      )}

      <fieldset className={styles.choice}>
        <legend>いま、どのくらい困っていますか?(選ばなくても大丈夫です)</legend>
        <div className={styles.severity}>
          {SEVERITIES.map((s) => (
            <button
              key={s.value}
              type="button"
              aria-pressed={edit.severity === s.value}
              onClick={() => patch({ severity: edit.severity === s.value ? null : s.value })}
            >
              {s.label}
            </button>
          ))}
        </div>
      </fieldset>

      {!!activity.days && (
        <label className={styles.check}>
          <input
            type="checkbox"
            checked={edit.include_activity}
            onChange={(e) => patch({ include_activity: e.target.checked })}
          />
          <span>
            お店での過ごし方も載せる
            <small>
              話しに来た日: {activity.days}日(うち深夜0〜5時: {activity.late_days}日)
              {activity.drinks?.map((d) => ` / ${d.name}×${d.count}`).join("")}
            </small>
          </span>
        </label>
      )}

      <label className={styles.fieldLabel}>
        <span>メモに載せる名前(書かなくても大丈夫です)</span>
        <input
          type="text"
          maxLength={MAX_PERSON_NAME}
          value={edit.person_name}
          onChange={(e) => patch({ person_name: e.target.value })}
        />
      </label>

      {mustChoose && (
        <p className={styles.note}>
          手形を押す前に、「死にたい・消えたい気持ち」を載せるかどうかを選んでください。
        </p>
      )}
      <div className={styles.actions}>
        <button type="button" className={styles.primary} disabled={busy || mustChoose} onClick={() => onStamp(edit)}>
          🐾 これで手形を押してもらう
        </button>
        <button type="button" className={styles.secondary} disabled={busy} onClick={() => onSave(edit)}>
          途中で保存
        </button>
      </div>
    </div>
  );
}
