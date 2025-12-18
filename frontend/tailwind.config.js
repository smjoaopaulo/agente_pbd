/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class', // Mantém o controle manual do tema escuro
  content: [
    "./index.html",               // Adicionado: importante para o Vite escanear o HTML raiz
    "./src/**/*.{js,ts,jsx,tsx}", // Escaneia todos os componentes React
  ],
  theme: {
    extend: {},
  },
  plugins: [
    require('@tailwindcss/typography'), // Ativa o plugin prose
  ],
}