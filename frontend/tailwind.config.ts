import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: "#14213D", soft: "#2A3A5C" },
        paper: "#EEF2F6",
        line: "#D5DDE7",
        muted: "#5B6B82",
        cell: { DEFAULT: "#0B7A75", dark: "#075E5A", tint: "#E0F2F1" },
        good: { DEFAULT: "#2B8A3E", tint: "#E3F4E6" },
        warn: { DEFAULT: "#C77700", tint: "#FFF3DC" },
        bad: { DEFAULT: "#C92A2A", tint: "#FDE8E8" },
      },
      fontFamily: { sans: ["'Archivo Variable'", "system-ui", "sans-serif"] },
      borderRadius: { pack: "10px" },
    },
  },
  plugins: [],
};
export default config;
