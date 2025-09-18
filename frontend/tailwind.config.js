/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class', // importante!
  content: [
    "./src/**/*.{js,jsx,ts,tsx}",
  ],
  theme: { extend: {} },
  plugins: [
    require('@tailwindcss/typography'),
  ],
}
