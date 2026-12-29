/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        redcinema: {
          50: "#fff1f1",
          500: "#dc2626",
          600: "#c91f1f",
          700: "#a51616",
        },
      },
    },
  },
  plugins: [],
};
