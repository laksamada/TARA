import type { Metadata } from "next"
import "@fontsource/fira-sans/latin-400.css"
import "@fontsource/fira-sans/latin-500.css"
import "@fontsource/fira-sans/latin-600.css"
import "@fontsource/fira-sans/latin-700.css"
import "@fontsource/fira-sans/latin-800.css"
import "@fontsource-variable/fira-code"
import "./globals.css"

export const metadata: Metadata = {
  title: "Tara | Pusat bantuan",
  description: "Laporkan masalah dan ikuti perkembangannya bersama Tara.",
  icons: { icon: "/tara.png" },
  robots: { index: false, follow: false },
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id">
      <body>{children}</body>
    </html>
  )
}
