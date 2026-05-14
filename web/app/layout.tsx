import "./globals.css";
import type { ReactNode } from "react";

export const metadata = {
  title: "Video Analysis Platform MVP",
  description: "项目级视频分析平台，支持全文总结、按主题、按时间线和字幕脚本联动。"
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
