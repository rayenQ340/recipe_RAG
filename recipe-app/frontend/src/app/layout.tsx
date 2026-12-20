import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "Tunisian Table",
  description: "Tunisian recipes: find one by name, or by what's in your kitchen.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400;12..96,600;12..96,800&display=swap"
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
