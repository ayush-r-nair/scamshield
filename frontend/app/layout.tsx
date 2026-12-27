import "./style.css";
export const metadata = {
  title: "ScamShield • Local risk assessment",
  description:
    "Inspect suspicious messages, emails, links and screenshots locally.",
  formatDetection: { telephone: false, email: false, address: false },
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
