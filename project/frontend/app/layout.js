import "./globals.css";

export const metadata = {
  title: 'AI Report Assistant',
  description: 'Document-aware AI chat',
}

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  )
}