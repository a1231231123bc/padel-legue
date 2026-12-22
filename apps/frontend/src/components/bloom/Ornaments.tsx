import { cn } from '@/lib/utils'
import type { CSSProperties, ReactNode } from 'react'
import { BLOOM, isBloom } from '@/lib/theme'

/** Lotus mark from the Bloom Padel Cup poster. */
export function Lotus({ width = 30, className, style }: { width?: number; className?: string; style?: CSSProperties }) {
  return (
    <svg
      aria-hidden
      width={width}
      height={(width * 25) / 40}
      viewBox="0 0 40 25"
      fill={BLOOM.ornament}
      className={className}
      style={style}
    >
      <path d="M20 2 C 26 8, 26 16, 20 23 C 14 16, 14 8, 20 2 Z" />
      <path d="M19 23 C 12 21, 8 15, 8 8 C 14 10, 18 15, 19 23 Z" opacity="0.85" />
      <path d="M21 23 C 28 21, 32 15, 32 8 C 26 10, 22 15, 21 23 Z" opacity="0.85" />
      <path d="M19 24 C 10 24, 3 20, 1 15 C 8 14, 15 17, 19 24 Z" opacity="0.65" />
      <path d="M21 24 C 30 24, 37 20, 39 15 C 32 14, 25 17, 21 24 Z" opacity="0.65" />
    </svg>
  )
}

/** ——— lotus ——— divider. Renders nothing outside the Bloom theme. */
export function LotusDivider({ className }: { className?: string }) {
  if (!isBloom) return null
  return (
    <div className={className} style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 10 }}>
      <div style={{ width: 75, height: 1, background: BLOOM.ornament, opacity: 0.7 }} />
      <Lotus width={30} />
      <div style={{ width: 75, height: 1, background: BLOOM.ornament, opacity: 0.7 }} />
    </div>
  )
}

const LEAVES: Array<[number, number, number, number]> = [
  [30, 92, -60, 1.0],
  [44, 76, 20, 0.95],
  [58, 62, -70, 0.9],
  [70, 46, 15, 0.85],
  [84, 32, -75, 0.75],
  [98, 20, 5, 0.65],
]

/** Leaf sprig used in screen corners. */
export function LeafSprig({ size = 120, style, flip = false }: { size?: number; style?: CSSProperties; flip?: boolean }) {
  return (
    <svg
      aria-hidden
      width={size}
      height={size}
      viewBox="0 0 120 120"
      fill="none"
      stroke={BLOOM.ornament}
      strokeWidth={1.3}
      strokeLinecap="round"
      style={{ position: 'absolute', pointerEvents: 'none', ...(flip ? { transform: 'scaleX(-1)' } : null), ...style }}
    >
      <path d="M8 118 C 40 90, 75 55, 112 8" />
      {LEAVES.map(([x, y, r, s]) => (
        <g key={`${x}-${y}`} transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`}>
          <path d="M0 0 C 6 -11, 24 -13, 34 0 C 24 13, 6 11, 0 0 Z" />
          <path d="M2 0 L30 0" />
        </g>
      ))}
    </svg>
  )
}

/**
 * Bloom card: muted outlined card with an optional pill label sitting on
 * its top border. Outside the Bloom theme it renders children as-is.
 */
export function BloomCard({
  label,
  children,
  className,
  style,
}: {
  label?: ReactNode
  children: ReactNode
  className?: string
  style?: CSSProperties
}) {
  if (!isBloom) return <>{children}</>
  return (
    <div
      // A class, not a style: callers set their own top margin with mt-*.
      className={cn(label && 'mt-3.5', className)}
      style={{
        position: 'relative',
        border: `1px solid ${BLOOM.border}`,
        borderRadius: 14,
        background: BLOOM.card,
        padding: label ? '24px 16px 14px' : '14px 16px',
        ...style,
      }}
    >
      {label ? (
        <div style={{ position: 'absolute', top: -14, left: '50%', transform: 'translateX(-50%)' }}>
          <span className="bloom-pill">{label}</span>
        </div>
      ) : null}
      {children}
    </div>
  )
}

export function BloomLogo({ variant = 'lockup', width, className }: { variant?: 'lockup' | 'logo'; width: number; className?: string }) {
  const base = import.meta.env.BASE_URL || '/'
  const src = `${base}bloom/${variant === 'lockup' ? 'bloom-lockup.svg' : 'bloom-logo.svg'}`
  // Fixed height (from the SVG viewBox) so nothing shifts while the image loads.
  const height = Math.round(variant === 'lockup' ? (width * 578) / 520 : width)
  return <img src={src} width={width} height={height} alt="Bloom Padel" className={className} draggable={false} />
}
