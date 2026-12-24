import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Page not found | Córdoba wildfires" };

export default function NotFound() {
  return (
    <main className="wrap not-found">
      <h1>Page not found</h1>
      <p className="body">There is no page at this address.</p>
      <Link href="/">All fires</Link>
    </main>
  );
}
