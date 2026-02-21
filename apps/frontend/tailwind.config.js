/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        tg: {
          bg: '#1c1c2e',
          secondary: '#252540',
          card: '#2a2a4a',
          accent: '#4de8b0',
          accent2: '#7b61ff',
          text: '#f0f0ff',
          muted: '#8888aa',
          border: 'rgba(255,255,255,0.08)',
          btn: '#4de8b0',
          'btn-text': '#0d1a14',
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
        'gradient-accent': 'linear-gradient(135deg, #4de8b0, #7b61ff)',
      },
    },
  },
  plugins: [],
}
