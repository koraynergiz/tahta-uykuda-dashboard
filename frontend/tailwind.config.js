/** Brand: dark navy, emerald, turquoise, white */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        navy: { 50: '#eef3fb', 100: '#d5e1f3', 700: '#13305a', 800: '#0e2547', 900: '#0b1f3a', 950: '#06142a' },
      },
      fontFamily: { sans: ['Inter', 'Segoe UI', 'Ubuntu', 'Cantarell', 'Noto Sans', 'sans-serif'] },
      keyframes: {
        breathe: { '0%,100%': { opacity: 0.55 }, '50%': { opacity: 1 } },
        rise: { '0%': { opacity: 0, transform: 'translateY(6px)' }, '100%': { opacity: 1, transform: 'none' } },
      },
      animation: { breathe: 'breathe 3s ease-in-out infinite', rise: 'rise .35s ease-out both' },
    },
  },
  plugins: [],
}
