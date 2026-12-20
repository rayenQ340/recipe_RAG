import Link from "next/link";

/** The name with a small eight-point star, the app's one decorative motif. */
export function Logo({ href = "/" }: { href?: string }) {
  return (
    <Link href={href} className="flex items-center gap-2 text-lg font-extrabold tracking-tight text-ink">
      <svg viewBox="0 0 24 24" className="h-6 w-6 text-door" aria-hidden="true">
        <path d="M12 1l3 7.5L22.5 12 15 15.5 12 23l-3-7.5L1.5 12 9 8.5z" fill="currentColor" />
        <rect x="8" y="8" width="8" height="8" transform="rotate(45 12 12)" fill="white" />
      </svg>
      Tunisian Table
    </Link>
  );
}
