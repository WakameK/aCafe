import CafeShell from "../../components/CafeShell";
import AtelierClient from "./AtelierClient";

export default function AtelierPage() {
  return (
    <CafeShell
      title="女性のアトリエ"
      description="「女性」が作ったモノが並べられている。話を聴いて、気持ちを形にしているらしい。"
    >
      <AtelierClient />
    </CafeShell>
  );
}
