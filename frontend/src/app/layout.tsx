import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NSE Filing Signal Screener | Signal vs. Noise",
  description:
    "Filters routine NSE compliance filings and enriches high-signal corporate disclosures with official NSE MCP live & historical market context.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col bg-slate-50 text-slate-900">
        <div className="flex-1">{children}</div>
        <footer className="border-t border-slate-200 bg-white mt-12">
          <div className="max-w-5xl mx-auto px-4 py-5 text-xs text-slate-500 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <p>
              Built by{" "}
              <a
                href="https://github.com/chinmaycodesheavy"
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-slate-700 hover:text-indigo-600 underline underline-offset-2"
              >
                Chinmay Anand
              </a>{" "}
              · Data via{" "}
              <span className="font-medium text-slate-700">
                NSE Official MCP (cm-market &amp; nse-bhavcopy)
              </span>{" "}
              &amp; public filings.
            </p>
            <p className="text-slate-400">
              For informational &amp; educational purposes only — not SEBI-registered investment advice.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
