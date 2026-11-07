import type { NextConfig } from "next";

// In production, images come from the site's own public address (see deploy/README.md).
const mediaOrigin = process.env.PUBLIC_MEDIA_ORIGIN
  ? new URL(process.env.PUBLIC_MEDIA_ORIGIN)
  : null;

const nextConfig: NextConfig = {
  images: {
    // The Django backend runs on 127.0.0.1 in dev, which Next.js 16 blocks
    // by default as an SSRF precaution for remote images. Safe here since
    // this is our own trusted backend, not a user-supplied URL.
    dangerouslyAllowLocalIP: !mediaOrigin,
    remotePatterns: [
      ...(mediaOrigin
        ? [
            {
              protocol: mediaOrigin.protocol.replace(":", "") as "http" | "https",
              hostname: mediaOrigin.hostname,
              port: mediaOrigin.port,
              pathname: "/media/**",
            },
          ]
        : []),
      // Images on external storage, when MEDIA_S3_PUBLIC_DOMAIN or a bucket URL is used.
      ...(process.env.MEDIA_STORAGE_ORIGIN
        ? [
            {
              protocol: new URL(process.env.MEDIA_STORAGE_ORIGIN).protocol.replace(":", "") as "http" | "https",
              hostname: new URL(process.env.MEDIA_STORAGE_ORIGIN).hostname,
              pathname: "/**",
            },
          ]
        : []),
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
