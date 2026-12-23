import { useEffect, useLayoutEffect } from 'react'
import { create } from 'zustand'
import type { User } from '@/lib/api/users'
import { applySkin, isBloom, type Skin } from '@/lib/theme'

const STORAGE_KEY = 'app_skin'

/** The skin of the last visit, so that the app opens in it at once. */
function savedSkin(): Skin {
  if (!isBloom) return 'bloom'
  try {
    return localStorage.getItem(STORAGE_KEY) === 'xmas' ? 'xmas' : 'bloom'
  } catch {
    return 'bloom'
  }
}

const useSkin = create<{ skin: Skin }>(() => ({ skin: savedSkin() }))

export const useIsXmas = () => useSkin((s) => s.skin === 'xmas')

/**
 * Paints the app in the skin the server gives this player. The accounting
 * pages live outside <App /> and keep the usual look: it is put back on unmount.
 */
export function useAppSkin(me: User | undefined) {
  const skin = useSkin((s) => s.skin)
  const fromServer = me?.holiday_theme

  useEffect(() => {
    if (!isBloom || fromServer === undefined) return
    const next: Skin = fromServer ? 'xmas' : 'bloom'
    useSkin.setState({ skin: next })
    try {
      localStorage.setItem(STORAGE_KEY, next)
    } catch {
      // storage unavailable
    }
  }, [fromServer])

  useLayoutEffect(() => {
    applySkin(skin)
    return () => applySkin('bloom')
  }, [skin])
}
