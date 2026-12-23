/**
 * Art of the «Рождество в Дубае» theme. The pictures are in public/xmas and are
 * loaded only when the theme is on.
 */
import { useLocation } from 'react-router-dom'
import type { CSSProperties } from 'react'

const src = (name: string) => `${import.meta.env.BASE_URL || '/'}xmas/${name}.svg`

export function XmasArt({ name, className, style }: { name: 'tower' | 'skyline'; className?: string; style?: CSSProperties }) {
  return (
    <img
      src={src(name)}
      alt=""
      aria-hidden
      draggable={false}
      className={`pointer-events-none absolute max-w-none ${className ?? ''}`}
      style={style}
    />
  )
}

/** Night sky behind every screen; the city stands at the foot of «Турниры». */
export function XmasScene() {
  const city = useLocation().pathname === '/tournaments'
  return (
    <div aria-hidden className="xmas-sky pointer-events-none fixed inset-0 max-w-md mx-auto z-0 overflow-hidden">
      <img src={src('stars')} alt="" className="absolute top-0 left-0 w-full" />
      <img
        src={src(city ? 'city' : 'dunes')}
        alt=""
        className="absolute left-0 w-full"
        style={{ bottom: city ? 66 : 0 }}
      />
    </div>
  )
}
