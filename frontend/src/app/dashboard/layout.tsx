import { AccountGate } from "@/components/AccountGate";

export default function Layout({ children }: { children: React.ReactNode }) {
  return <AccountGate farmer={false}>{children}</AccountGate>;
}
