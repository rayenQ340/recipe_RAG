import { Navbar } from "@/components/Navbar";

/** Pages for logged-in users (protected by src/middleware.ts). */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <Navbar />
      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </>
  );
}
