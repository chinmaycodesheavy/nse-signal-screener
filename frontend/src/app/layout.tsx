import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NSE Filing Signal Screener | Signal vs. Noise",
  description:
    "Filters routine NSE compliance filings and enriches high-signal corporate disclosures with official NSE MCP live & historical market context.",
};

const themeInitScript = `
try {
  const t = localStorage.getItem('nse_screener_theme_v1');
  if (t === 'dark' || (!t && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
    document.documentElement.classList.add('dark');
  }
} catch {}
`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-h-screen flex flex-col bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100 transition-colors">
        <div className="flex-1">{children}</div>
        <footer className="border-t border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 mt-12">
          <div className="max-w-5xl mx-auto px-4 py-5 text-xs text-slate-500 dark:text-slate-400 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <p>
              Built by{" "}
              <a
                href="https://github.com/chinmaycodesheavy"
                target="_blank"
                rel="noreferrer"
                className="font-semibold text-slate-700 dark:text-slate-200 hover:text-indigo-600 dark:hover:text-indigo-400 underline underline-offset-2"
              >
                Chinmay Anand
              </a>{" "}
              · Data via{" "}
              <span className="font-medium text-slate-700 dark:text-slate-300">
                NSE Official MCP (cm-market &amp; nse-bhavcopy)
              </span>{" "}
              &amp; public filings.
            </p>
            <p className="text-slate-400 dark:text-slate-500">
              For informational &amp; educational purposes only — not SEBI-registered investment advice.
            </p>
          </div>
        </footer>
      </body>
    </html>
  );
}
