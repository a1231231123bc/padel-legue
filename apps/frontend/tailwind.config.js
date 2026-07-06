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
        // Padel League design system (dark + re-themeable brand). Scoped under
        // the `.pl-theme` wrapper; see .pl-theme block in index.css.
        pl: {
          bg: 'var(--pl-bg)',
          surface: 'var(--pl-surface)',
          surface2: 'var(--pl-surface2)',
          surface3: 'var(--pl-surface3)',
          line: 'var(--pl-line)',
          line2: 'var(--pl-line2)',
          tx: 'var(--pl-tx)',
          mut: 'var(--pl-mut)',
          dim: 'var(--pl-dim)',
          ok: 'var(--pl-ok)',
          warn: 'var(--pl-warn)',
          bad: 'var(--pl-bad)',
          brand: 'var(--pl-brand)',
        },
      },
      fontFamily: {
        manrope: ['Manrope', 'sans-serif'],
        oswald: ['Oswald', 'sans-serif'],
      },
      borderRadius: {
        tg: '16px',
        'tg-sm': '10px',
        pl: '14px',
        'pl-md': '13px',
        'pl-lg': '16px',
        'pl-xl': '20px',
      },
      backgroundImage: {
        'gradient-accent': 'linear-gradient(135deg, var(--tg-accent), var(--tg-accent2))',
      },
    },
  },
  plugins: [],
}
