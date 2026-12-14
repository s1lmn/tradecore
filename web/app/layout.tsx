import type { Metadata } from "next";
import "@fontsource-variable/onest";
import "./style.css";

export const metadata: Metadata = {
  title: "TradeCore · Vector Trade",
  description:
    "Лаборатория торговых операций: от резерва и закупки до полной себестоимости.",
  robots: { index: false, follow: false },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru">
      <body>{children}</body>
    </html>
  );
}
