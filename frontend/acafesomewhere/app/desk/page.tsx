import Link from "next/link";
import CafeShell from "../../components/CafeShell";
import DeskClient from "./DeskClient";
import styles from "./page.module.css";

export default function DeskPage() {
  return (
    <CafeShell title="誰かと話す" description="席に座って誰かと会話できます。">
      <DeskClient />

      {/* テーブルの延長として、焚火へ移れる入口 */}
      <Link href="/bonfire" className={styles.bonfireLink}>
        <span className={styles.bonfireTitle}>テーブルを離れて、焚火を囲む →</span>
        <span className={styles.bonfireText}>
          火を囲んで、誰かと、ときどきAIたちと、ぽつぽつ話す。
        </span>
      </Link>
    </CafeShell>
  );
}
