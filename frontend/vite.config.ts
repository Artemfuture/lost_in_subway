import { defineConfig } from "vite";
import { resolve } from "node:path";

export default defineConfig(({ mode }) => {
  const portal = mode === "staff" ? "staff" : "passenger";
  return {
    resolve: {
      alias: {
        "@astryxdesign/theme-neutral/fonts.css": resolve(
          import.meta.dirname,
          "src/local-fonts.css",
        ),
      },
    },
    build: {
      outDir: `dist/${portal}`,
      rollupOptions: {
        input: resolve(import.meta.dirname, `${portal}.html`),
        output: {
          manualChunks: {
            framework: ["react", "react-dom", "react-dom/client"],
          },
        },
        // These are client-only SPAs; React Server Component markers are not used.
        onwarn(warning, warn) {
          if (
            warning.code === "MODULE_LEVEL_DIRECTIVE" &&
            warning.message.includes("use client")
          )
            return;
          warn(warning);
        },
      },
    },
  };
});
