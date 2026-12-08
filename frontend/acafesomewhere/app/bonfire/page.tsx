import Link from "next/link";
import CafeShell from "../../components/CafeShell";

// 焚火空間(Unity WebGL + Django Channels)ができたらここに埋め込む。今は準備中の案内だけ。
export default function BonfirePage() {
  return (
    <CafeShell title="焚火" description="まだ薪を集めているところです。もうしばらくお待ちください。">
      <p>
        <Link href="/playroom">← プレイコーナーに戻る</Link>
      </p>
    </CafeShell>
  );
}
