import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  images: {
    // The Django backend runs on 127.0.0.1 in dev, which Next.js 16 blocks
    // by default as an SSRF precaution for remote images. Safe here since
    // this is our own trusted backend, not a user-supplied URL.
    dangerouslyAllowLocalIP: true,
    remotePatterns: [
      {
        protocol: "http",
        hostname: "127.0.0.1",
        port: "8000",
        pathname: "/media/**",
      },
      {
        protocol: "http",
        hostname: "localhost",
        port: "8000",
        pathname: "/media/**",
      },
    ],
  },
};

export default nextConfig;
