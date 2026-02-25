/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        tg: {
          bg: 'var(--tg-bg)',
          secondary: 'var(--tg-secondary)',
          card: 'var(--tg-card)',
          accent: 'var(--tg-accent)',
          accent2: 'var(--tg-accent2)',
          text: 'var(--tg-text)',
          muted: 'var(--tg-muted)',
          border: 'var(--tg-border)',
          btn: 'var(--tg-btn)',
          'btn-text': 'var(--tg-btn-text)',
        },
      },
      fontFamily: {
        manrope: ['Manrope', 'sans-serif'],
      },
      borderRadius: {
        tg: '16px',
        'tg-sm': '10px',
      },
      backgroundImage: {
        'gradient-accent': 'linear-gradient(135deg, var(--tg-accent), var(--tg-accent2))',
      },
    },
  },
  plugins: [],
}
