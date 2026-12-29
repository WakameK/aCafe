import type { Metadata } from "next";
import CafeShell from "../../components/CafeShell";
import InfoSheetClient from "./InfoSheetClient";

export const metadata: Metadata = { title: "くまの情報提供書" };

export default function InfoSheetPage() {
  return (
    <CafeShell
      title="くまの情報提供書"
      description="マスターと話したことを、診察に持っていけるメモにまとめます。"
    >
      <InfoSheetClient />
    </CafeShell>
  );
}
