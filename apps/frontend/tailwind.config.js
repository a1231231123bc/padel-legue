/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        tg: {
          bg: 'var(--bg-app)',
          secondary: 'var(--bg-elevated)',
          card: 'var(--bg-surface)',
          accent: 'var(--accent-primary)',
          accent2: 'var(--accent-primary)',
          text: 'var(--text-primary)',
          muted: 'var(--text-secondary)',
          tertiary: 'var(--text-tertiary)',
          border: 'var(--border-crisp)',
          btn: 'var(--accent-primary)',
          'btn-text': '#0f1115',
          danger: 'var(--accent-danger)',
          warning: 'var(--accent-warning)',
        },
      },
      fontFamily: {
        manrope: ['Manrope', 'sans-serif'],
      },
      borderRadius: {
        tg: '16px',
        'tg-sm': '10px',
      },
    },
  },
  plugins: [],
}
