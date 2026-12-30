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
            __html: `try{
const root=document.documentElement.dataset, mode=localStorage.getItem('theme');
root.theme=mode==='system'?(matchMedia('(prefers-color-scheme:light)').matches?'light':'dark'):mode==='light'?'light':'dark';
root.density=localStorage.getItem('density')||'comfortable';
root.transparency=localStorage.getItem('transparency')||'auto';
}catch{}`,
          }}
        />
      </head>
      <body>{children}</body>
    </html>
  );
}
