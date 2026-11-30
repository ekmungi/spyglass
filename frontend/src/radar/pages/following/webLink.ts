// webLink: which stored address of a source may be opened as a link.

/**
 * The address as something safe to open: only an http or https address becomes a link. Anything else,
 * such as a javascript: address, is shown as plain text, whatever the service stored.
 */
export function webLink(address: string): string | null {
  try {
    const url = new URL(address)
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.href : null
  } catch {
    return null
  }
}

/** The start of the internal label an older service sent for a built-in source. */
const INTERNAL_LABEL = 'spyglass-builtin:'

/** The address an address field starts with: an internal label shows as an empty field. */
export function shownAddress(address: string): string {
  return address.startsWith(INTERNAL_LABEL) ? '' : address
}
