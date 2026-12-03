import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "INDUSTRIA INTELLIGENCE — India 2035",
  description:
    "Evidence-backed industrial opportunity intelligence platform for India (2035 horizon).",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased selection:bg-amber-100 selection:text-stone-900">
        {children}
      </body>
    </html>
  );
}
