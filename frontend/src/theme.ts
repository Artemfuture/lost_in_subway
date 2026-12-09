import { defineTheme } from "@astryxdesign/core/theme";
import { themes } from "./astryx-themes";

export const metroTheme = defineTheme({
  name: "metro",
  extends: themes.neutral,
  tokens: {
    "--color-accent": "#B8222B",
    "--color-text-primary": "#182B48",
    "--color-text-secondary": "#526176",
    "--color-background-body": "#F3F6FA",
    "--color-background-surface": "#FFFFFF",
    "--radius-container": "8px",
    "--font-family-body": '"Segoe UI", Arial, sans-serif',
    "--font-family-heading": '"Segoe UI", Arial, sans-serif',
  },
  components: { heading: { base: { color: "var(--color-text-primary)" } } },
});
