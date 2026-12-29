export default {
  poweredByHeader: false,
  experimental: { turbopackPluginRuntimeStrategy: "workerThreads" },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Referrer-Policy", value: "no-referrer" },
      ],
    }];
  },
  async rewrites() {
    return [
      {
        source: "/v1/:path*",
        destination:
          (process.env.WAYMARK_API_ORIGIN || process.env.CIVICASSIST_API_ORIGIN || "http://127.0.0.1:8000") +
          "/v1/:path*",
      },
    ];
  },
};
