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
        slate: {
          850: "#1a252f",
          900: "#161f27",
          950: "#0f161c",
        },
        workbench: {
          dark: "#1e2b37",
          surface: "#2c3e50",
          card: "#34495e",
          border: "#415b76",
          text: "#ecf0f1",
          muted: "#bdc3c7",
          dim: "#7f8c8d",
          accent: "#2d5a4a",
          alpha: "#7ba05b",
          alphaGlow: "#8bc34a",
          alert: "#e74c3c",
          alertBg: "#3b1e22",
          warning: "#f39c12",
        },
      },
    },
  },
  plugins: [],
};
export default config;
