import { defineConfig, type Plugin, type UserConfig } from "vite"

export const CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
  + "connect-src 'self'; frame-ancestors 'none'"

// Only `--mode mock` loads the stand-in API. A build never imports it.
async function standIn(): Promise<Plugin> {
  const { mock } = await import("./dev/mock.ts")
  return {
    name: "tara-mock",
    configureServer(server) { server.middlewares.use(mock()) },
    configurePreviewServer(server) { server.middlewares.use(mock()) },
  }
}

export default defineConfig(async ({ mode }): Promise<UserConfig> => ({
  plugins: mode === "mock" ? [await standIn()] : [],
  server: {
    fs: { allow: [".", "../storefront/lib"] },
    proxy: mode === "mock" ? undefined : { "/api": "http://localhost:8080" },
  },
  preview: { headers: { "Content-Security-Policy": CSP } },
  build: {
    target: "es2022",
    cssTarget: ["chrome123", "firefox120", "safari17.5"],
    // The policy has no font-src data:, so small font files must stay separate files.
    assetsInlineLimit: 0,
    rolldownOptions: {
      // Libraries change rarely, so browsers can keep that file between releases.
      output: { codeSplitting: { groups: [{ name: "vendor", test: /node_modules/ }] } },
      onwarn(warning, warn) {
        // This bundle runs entirely in the browser, so Motion's client boundary is redundant.
        if (warning.code === "MODULE_LEVEL_DIRECTIVE" && warning.message.includes("use client")
          && warning.id?.includes("framer-motion")) return
        warn(warning)
      },
    },
  },
}))
