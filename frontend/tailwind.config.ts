import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/components/**/*.{js,ts,jsx,tsx,mdx}",
    "./src/app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        udemy: {
          purple: "var(--udemy-purple)",
          "purple-deep": "var(--udemy-purple-deep)",
          black: "var(--udemy-black)",
          muted: "var(--udemy-muted)",
          white: "var(--udemy-white)",
          surface: "var(--udemy-surface)",
          border: "var(--udemy-border)",
          rating: "var(--udemy-rating)",
          badge: "var(--udemy-badge)",
        },
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "-apple-system", "sans-serif"],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      maxWidth: {
        container: "1340px",
      },
    },
  },
  plugins: [],
};

export default config;
