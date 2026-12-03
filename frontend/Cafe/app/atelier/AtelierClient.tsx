"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AtelierApiError,
  EMOTION_LABELS,
  EMOTIONS,
  atelierApi,
  type Sculpture,
  type TankState,
} from "../../lib/atelierApi";
import { renderThumbnail } from "../../components/atelier/thumbnails";
import styles from "./page.module.css";

// three.js はブラウザでしか動かないので、サーバー側では描画しない
const SculptureStage = dynamic(() => import("../../components/atelier/SculptureStage"), {
  ssr: false,
  loading: () => <div className={styles.stageLoading}>台座を運んでいます…</div>,
});

type Tab = "gallery" | "storage";

const SOURCE_LABELS = { sosuke: "マスターとの会話から", desk: "誰かとの会話から" } as const;
const FUSE_POLL_MS = 4000;
const FUSE_POLL_MAX = 30;

// =====================================================================
// 一覧の1枚
// =====================================================================
function SculptureCard({ sculpture, onOpen }: { sculpture: Sculpture; onOpen: () => void }) {
  const [src, setSrc] = useState<string | null>(null);

  useEffect(() => {
    // 画面描画を止めないよう、少し後で画像にする
    const id = window.setTimeout(() => {
      try {
        setSrc(renderThumbnail(sculpture));
      } catch {
        setSrc(null);
      }
    }, 0);
    return () => window.clearTimeout(id);
  }, [sculpture]);

  return (
    <li className={styles.card}>
      <button type="button" className={styles.cardButton} onClick={onOpen}>
        <div className={styles.niche}>
          {src ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={src} alt={`作品「${sculpture.title}」`} />
          ) : (
            <span className={styles.nicheEmpty}>…</span>
          )}
        </div>
        <div className={styles.plaque}>
          <span className={styles.plaqueTitle}>{sculpture.title}</span>
          {sculpture.is_mine && sculpture.alias ? (
            <span className={styles.plaqueAlias}>あなたの呼び名:{sculpture.alias}</span>
          ) : null}
          {sculpture.is_fused ? <span className={styles.badgeFused}>欠片から</span> : null}
          {sculpture.is_mine ? <span className={styles.badgeMine}>あなたの</span> : null}
        </div>
      </button>
    </li>
  );
}

// =====================================================================
// ゴミ箱タンク
// =====================================================================
// 溜まり具合を数字ではなく、ひとことで伝える
function tankWords(count: number, capacity: number): string {
  if (count <= 0) return "タンクの中は空っぽだ。";
  const ratio = count / capacity;
  if (ratio < 0.35) return "少しだけ、ゴミがたまっている。";
  if (ratio < 0.6) return "ゴミがそこそこたまっている。";
  if (ratio < 0.8) return "いろんなゴミが入っている。";
  return "ゴミがあふれだしそうだ。";
}

function Tank({ tank, fusing }: { tank: TankState | null; fusing: boolean }) {
  if (!tank) return null;
  const slots = Array.from({ length: tank.capacity }, (_, i) => tank.colors[i] ?? null);
  return (
    <div className={styles.tank} aria-label={`ゴミ箱タンク ${tank.count} / ${tank.capacity}`}>
      <div className={styles.tankGlass}>
        {slots.map((color, i) => (
          <span
            key={i}
            className={color ? styles.tankShard : styles.tankEmpty}
            style={color ? { background: color } : undefined}
          />
        ))}
      </div>
      <div className={styles.tankText}>
        <strong>ゴミ箱タンク</strong>
        <span>{fusing ? "あふれた欠片を、彼女がどこかへ運んでいった…" : tankWords(tank.count, tank.capacity)}</span>
      </div>
    </div>
  );
}

// =====================================================================
// 1作品を眺める
// =====================================================================
type DetailProps = {
  sculpture: Sculpture;
  onClose: () => void;
  onChanged: (s: Sculpture) => void;
  onBroken: (result: { keptFragment: boolean; fusing: boolean; tank: TankState }) => void;
  onError: (message: string) => void;
};

function SculptureDetail({ sculpture, onClose, onChanged, onBroken, onError }: DetailProps) {
  const [title, setTitle] = useState(sculpture.title);
  const [alias, setAlias] = useState(sculpture.alias ?? "");
  const [saving, setSaving] = useState(false);
  const [confirmBreak, setConfirmBreak] = useState(false);
  const [burnAll, setBurnAll] = useState(false);
  const [breaking, setBreaking] = useState(false);
  const breakRequest = useRef<ReturnType<typeof atelierApi.breakIt> | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !breaking) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, breaking]);

  const save = async (changes: Parameters<typeof atelierApi.update>[1]) => {
    setSaving(true);
    try {
      onChanged(await atelierApi.update(sculpture.id, changes));
    } catch (e) {
      onError(e instanceof AtelierApiError ? e.message : "保存できませんでした");
    } finally {
      setSaving(false);
    }
  };

  const startBreak = () => {
    // 砕ける演出とAPIを同時に始め、演出が終わったら結果を待って閉じる
    breakRequest.current = atelierApi.breakIt(sculpture.id, !burnAll);
    breakRequest.current.catch(() => undefined);
    setConfirmBreak(false);
    setBreaking(true);
  };

  const finishBreak = async () => {
    try {
      const res = await breakRequest.current!;
      onBroken({ keptFragment: res.kept_fragment, fusing: res.fusing, tank: res.tank });
    } catch {
      setBreaking(false);
      onError("うまく壊れなかったみたい。もう一度試してみて");
    }
  };

  const strong = EMOTIONS.filter((e) => sculpture.params.emotions[e] >= 0.3).sort(
    (a, b) => sculpture.params.emotions[b] - sculpture.params.emotions[a]
  );

  return (
    <div className={styles.overlay} role="dialog" aria-modal="true" aria-label={`作品「${sculpture.title}」`}>
      <div className={styles.detail}>
        <button type="button" className={styles.close} onClick={onClose} disabled={breaking} aria-label="閉じる">
          ×
        </button>

        <div className={styles.stage}>
          <SculptureStage
            params={sculpture.params}
            seed={sculpture.seed}
            breaking={breaking}
            burnAll={burnAll}
            onBroken={finishBreak}
          />
          {!breaking ? <p className={styles.stageHint}>ドラッグで回す・ホイールやピンチで近づく</p> : null}
        </div>

        <div className={styles.info}>
          <h3 className={styles.detailTitle}>{sculpture.title}</h3>

          {sculpture.is_fused ? (
            <p className={styles.meta}>名前も知らない誰かたちの欠片 {sculpture.fragment_count} 個から</p>
          ) : null}

          {sculpture.is_mine ? (
            <>
              {sculpture.alias ? <p className={styles.meta}>あなたの呼び名:{sculpture.alias}</p> : null}
              {sculpture.ayaka_title && sculpture.ayaka_title !== sculpture.title ? (
                <p className={styles.meta}>彼女がつけた原題:「{sculpture.ayaka_title}」</p>
              ) : null}
              {sculpture.source ? <p className={styles.meta}>{SOURCE_LABELS[sculpture.source]}</p> : null}
              {strong.length ? (
                <p className={styles.emotions}>
                  {strong.map((e) => (
                    <span key={e}>{EMOTION_LABELS[e]}</span>
                  ))}
                </p>
              ) : null}
            </>
          ) : null}

          {sculpture.note ? <blockquote className={styles.note}>{sculpture.note}</blockquote> : null}

          {sculpture.is_mine && !breaking ? (
            <div className={styles.ownerArea}>
              <form
                className={styles.renameForm}
                onSubmit={(e) => {
                  e.preventDefault();
                  save({ title, alias });
                }}
              >
                <label>
                  みんなに見える名前
                  <input value={title} maxLength={40} onChange={(e) => setTitle(e.target.value)} placeholder={sculpture.ayaka_title} />
                </label>
                <label>
                  あなただけの呼び名
                  <input value={alias} maxLength={40} onChange={(e) => setAlias(e.target.value)} placeholder="(なくてもいい)" />
                </label>
                <button type="submit" disabled={saving}>
                  名前をつける
                </button>
              </form>

              <div className={styles.ownerActions}>
                {sculpture.status === "stored" ? (
                  <button type="button" disabled={saving} onClick={() => save({ status: "displayed" })}>
                    また展示する
                  </button>
                ) : (
                  <button type="button" disabled={saving} onClick={() => save({ status: "stored" })}>
                    持って帰る(収蔵庫へ仕舞う)
                  </button>
                )}
                <button type="button" className={styles.breakButton} onClick={() => setConfirmBreak(true)}>
                  ぶっ壊す
                </button>
              </div>

              {confirmBreak ? (
                <div className={styles.confirm}>
                  <p>
                    壊すと、この作品も名前も、もう戻ってきません。
                    <br />
                    残った欠片は彼女が拾って、いつか別の何かに変えるそうです(誰のものだったかは残りません)。
                  </p>
                  <label className={styles.burnOption}>
                    <input type="checkbox" checked={burnAll} onChange={(e) => setBurnAll(e.target.checked)} />
                    欠片も残さず燃やす
                  </label>
                  <div className={styles.ownerActions}>
                    <button type="button" className={styles.breakButton} onClick={startBreak}>
                      壊す
                    </button>
                    <button type="button" onClick={() => setConfirmBreak(false)}>
                      やめておく
                    </button>
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}

// =====================================================================
// アトリエ全体
// =====================================================================
export default function AtelierClient() {
  const [tab, setTab] = useState<Tab>("gallery");
  const [gallery, setGallery] = useState<Sculpture[]>([]);
  const [storage, setStorage] = useState<Sculpture[]>([]);
  const [tank, setTank] = useState<TankState | null>(null);
  const [selected, setSelected] = useState<Sculpture | null>(null);
  const [loading, setLoading] = useState(true);
  const [voice, setVoice] = useState("持って帰るもぶっ壊すもご自由にどうぞ！それもうウチのじゃないから！");
  const [fusing, setFusing] = useState(false);
  const [listening, setListening] = useState(false);
  const fusePoll = useRef<number | null>(null);

  const load = useCallback(async () => {
    try {
      const [g, s] = await Promise.all([atelierApi.gallery(), atelierApi.storage()]);
      setGallery(g.sculptures);
      setTank(g.tank);
      setStorage(s.sculptures);
      return g.sculptures;
    } catch {
      setVoice("……今日はアトリエの扉が開かないみたい。(サーバーにつながりませんでした)");
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const first = window.setTimeout(load, 0);
    return () => {
      window.clearTimeout(first);
      if (fusePoll.current) window.clearInterval(fusePoll.current);
    };
  }, [load]);

  // タンクが満タンになったら、新しい作品が並ぶまで様子を見る
  const waitForFusion = useCallback(
    (knownIds: Set<number>) => {
      setFusing(true);
      let tries = 0;
      if (fusePoll.current) window.clearInterval(fusePoll.current);
      fusePoll.current = window.setInterval(async () => {
        tries += 1;
        const items = await load();
        const born = items?.find((s) => s.is_fused && !knownIds.has(s.id));
        if (born || tries >= FUSE_POLL_MAX) {
          window.clearInterval(fusePoll.current!);
          fusePoll.current = null;
          setFusing(false);
          if (born) setVoice(`できた。「${born.title}」。誰のでもないから、もう誰にも壊せないよ。`);
        }
      }, FUSE_POLL_MS);
    },
    [load]
  );

  const replace = (updated: Sculpture) => {
    setSelected(updated);
    load();
  };

  const listen = async () => {
    setListening(true);
    try {
      const made = await atelierApi.listen();
      setVoice(`聴かせてもらったよ。「${made.title}」って名前にして、展示室に置いといた。`);
      await load();
      setTab("gallery");
      setSelected(made);
    } catch (e) {
      if (e instanceof AtelierApiError && e.status === 409) {
        setVoice("まだ聴かせてもらった話が少ないかな。マスターや誰かと、もう少し話してきてよ。");
      } else {
        const reason = e instanceof AtelierApiError && e.reason ? `(${e.reason})` : "";
        setVoice(`ごめん、今は手が動かないみたい。また後でね。${reason}`);
      }
    } finally {
      setListening(false);
    }
  };

  const items = tab === "gallery" ? gallery : storage;

  return (
    <div className={styles.atelier}>
      <p className={styles.voice}>『{voice}』</p>

      <div className={styles.toolbar}>
        <div className={styles.tabs} role="tablist">
          <button type="button" role="tab" aria-selected={tab === "gallery"} onClick={() => setTab("gallery")}>
            展示室
          </button>
          <button type="button" role="tab" aria-selected={tab === "storage"} onClick={() => setTab("storage")}>
            収蔵庫<small>(あなたにだけ見える)</small>
          </button>
        </div>
        <button type="button" className={styles.listenButton} onClick={listen} disabled={listening}>
          {listening ? "彼女が聴いています…" : "最近の話を聴かせる"}
        </button>
      </div>

      <Tank tank={tank} fusing={fusing} />

      <section className={styles.wall} aria-live="polite">
        {loading ? (
          <p className={styles.empty}>灯りをつけています…</p>
        ) : items.length === 0 ? (
          <p className={styles.empty}>
            {tab === "gallery"
              ? "まだ何も置かれていない。マスターや誰かと話していると、そのうち彼女が何か作るみたい。"
              : "収蔵庫は空っぽ。展示室の作品から「持って帰る」と、ここに仕舞われます。"}
          </p>
        ) : (
          <ul className={styles.grid}>
            {items.map((s) => (
              <SculptureCard key={`${s.id}:${s.seed}`} sculpture={s} onOpen={() => setSelected(s)} />
            ))}
          </ul>
        )}
      </section>

      {selected ? (
        <SculptureDetail
          key={selected.id}
          sculpture={selected}
          onClose={() => setSelected(null)}
          onChanged={replace}
          onError={(m) => setVoice(m)}
          onBroken={({ keptFragment, fusing: startedFusing, tank: newTank }) => {
            setSelected(null);
            setTank(newTank);
            if (startedFusing) {
              setVoice("あ、タンクがいっぱいになった。ちょっと待ってて、何か作る。");
              waitForFusion(new Set(gallery.map((s) => s.id)));
            } else {
              setVoice(keptFragment ? "欠片、もらっとくね。" : "跡形もなく燃やしといた。すっきりした？");
            }
            load();
          }}
        />
      ) : null}
    </div>
  );
}
