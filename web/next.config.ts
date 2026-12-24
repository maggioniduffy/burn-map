import type { NextConfig } from "next";

// Social previews need the public address. Vercel provides it; elsewhere set NEXT_PUBLIC_SITE_URL.
const vercel = process.env.VERCEL_PROJECT_PRODUCTION_URL;
const site = process.env.NEXT_PUBLIC_SITE_URL ?? (vercel && `https://${vercel}`);

const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true,
  env: site ? { NEXT_PUBLIC_SITE_URL: site } : {},
};

export default nextConfig;
