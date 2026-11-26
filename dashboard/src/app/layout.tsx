import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NEXUS BCI Telemetry Workbench",
  description: "Real-time EEG signal processing and wheelchair motor telemetry dashboard",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="bg-slate-900 text-workbench-text min-h-screen antialiased">
        {children}
      </body>
    </html>
  );
}
