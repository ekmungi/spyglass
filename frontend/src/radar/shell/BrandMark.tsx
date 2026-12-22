// BrandMark: the peacock feather of Spyglass in the colours of the theme around it (--mark, see shell.css).
// The shapes are those of assets/icon/spyglass.svg; tests/test_app_icon.py compares them.

/** The feather, `size` pixels high and wide. Decorative: the name of the program stands beside it or in its label. */
export function BrandMark({ size }: { size: number }) {
  return (
    <svg className="r-mark" viewBox="0 0 48 48" width={size} height={size} aria-hidden="true" focusable="false">
      <path d="M22.6 28.1C18.2 34.7 15.6 39.4 15.9 46.2" fill="none" stroke="var(--mark-shade)" strokeWidth="4" strokeLinecap="round" />
      <path d="M38.8 4.0C44.5 11.5 45.7 21.2 40.8 28.5C39.1 31.0 37.1 32.8 34.9 34.3L30.2 29.1L31.3 35.9C26.7 37.8 21.4 38.0 16.3 37.5C13.9 32.9 12.1 28.0 12.1 22.9L18.8 21.4L12.3 19.1C12.8 16.4 13.8 13.9 15.4 11.4C20.4 4.1 29.8 1.5 38.8 4.0Z" fill="var(--mark)" stroke="var(--mark)" strokeWidth="1.4" strokeLinejoin="round" />
      <path d="M24.2 25.7L17.4 35.9" fill="none" stroke="var(--mark-shade)" strokeWidth="2.6" strokeLinecap="round" />
      <circle cx="29.8" cy="17.5" r="9.8" fill="#ffc229" />
      <circle cx="28.8" cy="18.9" r="5.3" fill="#4d2470" />
    </svg>
  )
}
