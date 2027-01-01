import { readFileSync } from "node:fs";

import "./style.css";

// Chrome rechecks the favicon on fragment changes, even during offline replay.
const icon = readFileSync("public/icon.svg", "base64");
export const viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};
export const metadata = {
  icons: {
    icon: "data:image/svg+xml;base64," + icon,
    apple:
      (process.env.NEXT_PUBLIC_BASE_PATH || "") + "/brand/apple-touch-icon.png",
  },
  title: "Traceweld · Incident operations",
  description: "Incident timelines and recorded diagnostic evidence.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `document.documentElement.dataset.theme=matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"`,
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
