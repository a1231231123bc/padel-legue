import { create } from 'zustand'
import type { Court, User } from '@/lib/api'

interface BookingDraft {
  court: Court | null
  date: string        // "2026-03-15"
  startTime: string   // "15:00"
  durationHours: number
  players: User[]
  paymentMethod: string
}

interface BookingStore {
  draft: BookingDraft
  setCourt: (court: Court) => void
  setDate: (date: string) => void
  setStartTime: (time: string) => void
  setDurationHours: (h: number) => void
  addPlayer: (user: User) => void
  removePlayer: (userId: number) => void
  setPaymentMethod: (method: string) => void
  reset: () => void
}

const initialDraft: BookingDraft = {
  court: null,
  date: '',
  startTime: '',
  durationHours: 1,
  players: [],
  paymentMethod: 'card',
}

export const useBookingStore = create<BookingStore>((set) => ({
  draft: initialDraft,

  setCourt: (court) => set((s) => ({ draft: { ...s.draft, court } })),
  setDate: (date) => set((s) => ({ draft: { ...s.draft, date, startTime: '' } })),
  setStartTime: (startTime) => set((s) => ({ draft: { ...s.draft, startTime } })),
  setDurationHours: (durationHours) => set((s) => ({ draft: { ...s.draft, durationHours } })),
  addPlayer: (user) =>
    set((s) => ({
      draft: {
        ...s.draft,
        players: s.draft.players.find((p) => p.id === user.id)
          ? s.draft.players
          : [...s.draft.players, user],
      },
    })),
  removePlayer: (userId) =>
    set((s) => ({
      draft: { ...s.draft, players: s.draft.players.filter((p) => p.id !== userId) },
    })),
  setPaymentMethod: (paymentMethod) =>
    set((s) => ({ draft: { ...s.draft, paymentMethod } })),
  reset: () => set({ draft: initialDraft }),
}))
