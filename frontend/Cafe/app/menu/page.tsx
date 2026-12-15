import CafeShell from "../../components/CafeShell";
import MenuClient from "./MenuClient";

export default function MenuPage() {
  return (
    <CafeShell title="メニュー" description="一杯ごとに、伝わる気持ちがあります。">
      <MenuClient />
    </CafeShell>
  );
}
