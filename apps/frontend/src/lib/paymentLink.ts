export interface RecentLink {
  link: string
  title: string
  price_aed: number | null
}

/** The same rule as on the server: only Ziina's own pages. */
export const isPaymentLink = (text: string) =>
  text.length <= 300 && /^https:\/\/(pay\.|www\.)?ziina\.com\/[^\s/?#]+([/?#]\S*)?$/.test(text)

/** Pasted together with a note («… Будни, утро»), only the link stays. */
export const linkFrom = (text: string) => text.match(/https:\/\/(?:pay\.|www\.)?ziina\.com\/\S+/)?.[0] ?? text.trim()
