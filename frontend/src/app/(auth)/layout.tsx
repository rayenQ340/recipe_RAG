import { Logo } from "@/components/Logo";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="grid min-h-screen md:grid-cols-[1fr_1.2fr]">
      <div className="tiles hidden md:block" aria-hidden="true" />
      <div className="flex flex-col px-6 py-6">
        <Logo />
        <div className="flex flex-1 items-center justify-center py-10">{children}</div>
      </div>
    </main>
  );
}
