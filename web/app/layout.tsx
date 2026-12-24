import type { Metadata, Viewport } from "next";
import { Archivo } from "next/font/google";
import "./globals.css";

const archivo = Archivo({ subsets: ["latin"], axes: ["wdth"], variable: "--font-archivo" });

const site = process.env.NEXT_PUBLIC_SITE_URL;

export const metadata: Metadata = {
  ...(site ? { metadataBase: new URL(site) } : {}),
  title: "Córdoba wildfires",
  description: "Burn severity of wildfires in Córdoba, Argentina, mapped from Sentinel-2 images and compared with the official figures.",
};

export const viewport: Viewport = { themeColor: "#e6eae7" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={archivo.variable}>
      <body>
        <div className="site">{children}</div>
      </body>
    </html>
  );
}
