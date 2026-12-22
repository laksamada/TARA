import type { Metadata } from "next"
import "@fontsource-variable/plus-jakarta-sans"
import "@fontsource/instrument-serif/latin-400-italic.css"
import "./globals.css"

export const metadata: Metadata = {
  title: "Sela",
  description: "Temukan lampu, kursi, keramik, dan tekstil Sela. Simpan pilihanmu dan pesan dari Sela Studio Bandung.",
  robots: { index: false, follow: false },
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="id"><body>{children}</body></html>
}
