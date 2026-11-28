import type { Metadata } from "next"
import { Fraunces, Geist_Mono, Inter } from "next/font/google"

import "@workspace/ui/globals.css"
import "./theme.css"
import { ThemeProvider } from "@/components/theme-provider"
import { cn } from "@workspace/ui/lib/utils"

const inter = Inter({
  subsets: ["latin", "latin-ext"],
  variable: "--font-sans",
})
const fontSerif = Fraunces({
  subsets: ["latin", "latin-ext"],
  variable: "--font-serif",
})
const fontMono = Geist_Mono({ subsets: ["latin"], variable: "--font-mono" })

export const metadata: Metadata = {
  title: "Live Again",
  description: "Aileler için anı hatırlama uygulaması",
}

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode
}>) {
  return (
    <html
      lang="tr"
      suppressHydrationWarning
      className={cn(
        "antialiased",
        fontMono.variable,
        fontSerif.variable,
        "font-sans",
        inter.variable
      )}
    >
      <body>
        <ThemeProvider>{children}</ThemeProvider>
      </body>
    </html>
  )
}
