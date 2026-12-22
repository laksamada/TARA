import { defineConfig } from "vite"

export default defineConfig({
  base: "/tara/",
  build: {
    target: "es2022",
    rolldownOptions: {
      onwarn(warning, warn) {
        // This bundle runs entirely in the browser, so Motion's client boundary is redundant.
        if (warning.code === "MODULE_LEVEL_DIRECTIVE" && warning.message.includes("use client")
          && warning.id?.includes("framer-motion")) return
        warn(warning)
      },
    },
  },
})
