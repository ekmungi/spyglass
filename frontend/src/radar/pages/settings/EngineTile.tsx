// EngineTile: an engine's mark, a small square tile. An engine whose owner gives out a picture file shows that
// file as it is, on a neutral tile; the one mark still taken from an icon set is drawn in one colour on a colour
// of the tile's own, and every other engine shows its two letters on its colour.
import type { CSSProperties } from 'react'
import type { EngineRow } from './api'
import { BRAND_MARKS, IMAGE_MARKS } from './brandMarks'
import { monogramOf, tileColourOf } from './engineFacts'

export interface EngineTileProps {
  engine: Pick<EngineRow, 'id' | 'label'>
  /** `sm` in the block "Which AI does what", the default on the cards. */
  size?: 'sm' | 'md'
}

/** The tile; it is hidden from screen readers, because the engine's name always stands beside it. */
export function EngineTile({ engine, size = 'md' }: EngineTileProps) {
  const image = IMAGE_MARKS[engine.id]
  const mark = image ? undefined : BRAND_MARKS[engine.id]
  // The zoom enlarges a file that carries an empty margin; the file itself is never changed.
  const style = { '--rst-tile-bg': tileColourOf(engine), '--rst-mark-zoom': image?.zoom ?? 1 } as CSSProperties
  const kind = image ? 'rst-tile--image' : mark ? 'rst-tile--mark' : ''
  const classes = ['rst-tile', size === 'sm' ? 'rst-tile--sm' : '', kind].filter(Boolean).join(' ')
  return (
    <span className={classes} style={style} aria-hidden="true">
      {image ? (
        // Two files are told apart by the theme in the stylesheet; a single file serves both themes.
        image.dark ? (
          <>
            <img className="rst-tile__img rst-tile__img--light" src={image.light} alt="" />
            <img className="rst-tile__img rst-tile__img--dark" src={image.dark} alt="" />
          </>
        ) : (
          <img className="rst-tile__img rst-tile__img--any" src={image.light} alt="" />
        )
      ) : mark ? (
        <svg viewBox="0 0 24 24" fill="currentColor" focusable="false" xmlns="http://www.w3.org/2000/svg">
          <path d={mark.path} />
        </svg>
      ) : (
        monogramOf(engine)
      )}
    </span>
  )
}
