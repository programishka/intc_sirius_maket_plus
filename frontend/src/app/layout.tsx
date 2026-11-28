import type { Metadata } from "next";
import type { ReactNode } from "react";
import { AuthProvider } from "../entities/user/AuthProvider";
import "./fonts.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Цифровой макет · ИНТЦ Сириус",
  description:
    "Локальный цифровой макет ИНТЦ Сириус и состояние соединения с API.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body><AuthProvider>{children}</AuthProvider></body>
    </html>
  );
}
