import type { Config } from "tailwindcss";

// One theme, deliberately. A theme switcher is a preference surface, and this
// tool has no preferences to store - every pixel here exists to make a finding
// readable.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        border: "hsl(214 20% 88%)",
        input: "hsl(214 20% 88%)",
        ring: "hsl(215 25% 40%)",
        background: "hsl(0 0% 100%)",
        foreground: "hsl(222 30% 14%)",
        muted: { DEFAULT: "hsl(210 20% 97%)", foreground: "hsl(215 15% 45%)" },
        accent: { DEFAULT: "hsl(210 20% 95%)", foreground: "hsl(222 30% 14%)" },
        // Verdicts and severities are the only colour that carries meaning.
        broken: { DEFAULT: "hsl(0 65% 42%)", soft: "hsl(0 70% 96%)" },
        stale: { DEFAULT: "hsl(32 80% 38%)", soft: "hsl(38 90% 95%)" },
        consistent: { DEFAULT: "hsl(150 45% 32%)", soft: "hsl(150 50% 96%)" },
        unverifiable: { DEFAULT: "hsl(215 15% 45%)", soft: "hsl(210 20% 96%)" },
      },
      fontFamily: {
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Consolas", "monospace"],
      },
      borderRadius: { md: "0.375rem", lg: "0.5rem" },
    },
  },
  plugins: [],
} satisfies Config;
