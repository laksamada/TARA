import { PHASE_DEVELOPMENT_SERVER } from "next/constants.js"

export default function config(phase) {
  const development = phase === PHASE_DEVELOPMENT_SERVER
  return {
    trailingSlash: true,
    images: { unoptimized: true },
    devIndicators: false,
    ...(development
      ? {
          rewrites: async () => [
            { source: "/api/:path*", destination: "http://127.0.0.1:8001/api/:path*" },
          ],
        }
      : { output: "export" }),
  }
}
