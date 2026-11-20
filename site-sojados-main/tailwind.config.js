/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        display: ['Poppins', 'Inter', 'system-ui', 'sans-serif'],
      },
      colors: {
        brand: {
          50: '#eef4ef', 100: '#dbe8de', 200: '#b5d0bc', 300: '#86b294', 400: '#56906b',
          500: '#2f7350', 600: '#145a3c', 700: '#0b4d33', 800: '#06402B', 900: '#04301f', 950: '#021d13',
        },
        cream: { 50: '#FBF9F1', 100: '#F6F3E6', 200: '#EDE8D0', 300: '#E2DBBA', 400: '#D3C99D', 500: '#BFB37E' },
        ink: { DEFAULT: '#11241b', muted: '#56655c' },
      },
      boxShadow: {
        soft: '0 1px 2px rgba(6,64,43,0.04), 0 10px 30px -14px rgba(6,64,43,0.18)',
        lift: '0 24px 60px -20px rgba(6,64,43,0.35)',
      },
    },
  },
  plugins: [],
};
