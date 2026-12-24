import "./globals.css";
import Marimo from "../components/Marimo/Marimo";

export const metadata = {
  title: "くまの隠れ家",
  description: "静かな時間を過ごせる、くまの隠れ家。",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ja">
      <body>
        {children}
        {/* どのページにいても、画面の右下にマリモがいる */}
        <Marimo />
      </body>
    </html>
  );
}
