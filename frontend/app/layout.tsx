import type { Metadata } from "next";
import "./globals.css";
import { AppProvider } from "@/components/AppContext";

export const metadata: Metadata = {
  title: "FinSight AI — Financial Intelligence & Investment Research Copilot",
  description:
    "Analyze annual reports, extract financial metrics, calculate ratios, detect anomalies, compare companies, and ask evidence-backed questions.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className="antialiased min-h-screen">
        <AppProvider>{children}</AppProvider>
      </body>
    </html>
  );
}
