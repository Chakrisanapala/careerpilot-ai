/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        display: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Menlo", "monospace"],
      },
      colors: {
        blush: {
          50: "#FFF5F7",
          100: "#FFF0F4",
          150: "#FBECEF",
          200: "#F9E4EA",
          300: "#F5E1E6",
          400: "#E7BAC6",
          500: "#D17C96",
          600: "#B84468",
          700: "#963353",
        },
        charcoal: {
          DEFAULT: "#182421",
          hover: "#2B3B36",
          text: "#17231F",
          secondary: "#52605B",
          muted: "#68716E",
        },
      },
      borderRadius: {
        card: "12px",
        btn: "9px",
      },
      boxShadow: {
        soft: "0 1px 2px rgba(23,35,31,0.03), 0 1px 3px rgba(23,35,31,0.02)",
        cardHover: "0 6px 18px -6px rgba(184,68,104,0.10), 0 2px 6px -2px rgba(23,35,31,0.04)",
      },
    },
  },
  plugins: [],
};
