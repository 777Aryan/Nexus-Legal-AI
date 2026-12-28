import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: process.env.NEXUS_STATIC_EXPORT === "1" ? "export" : undefined,
};

export default nextConfig;
