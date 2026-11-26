// Menu: a trigger plus a keyboard-navigable popover list, for actions kept out of sight. The list
// opens out of the trigger's corner and stays mounted while it fades away (usePresence).
import { cloneElement, useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactElement, type ReactNode } from 'react'
import { IconSelected } from './icons'
import { usePresence } from './usePresence'

/**
 * What a row is: an `item` (the default, an action), a `radio` (one choice among several, announced with
 * its state), a `heading` that names the rows below it, or a `note`, one quiet sentence. A heading and a
 * note are text; the arrow keys skip them.
 */
export type MenuItemKind = 'item' | 'radio' | 'heading' | 'note'

export interface MenuItem {
  id: string
  label: string
  onSelect: () => void
  disabled?: boolean
  checked?: boolean
  hint?: string
  kind?: MenuItemKind
  /** A small mark before the label (an engine's tile, for example); hidden from screen readers by the caller. */
  icon?: ReactNode
  /** Leave the list open after this row is chosen, for a choice that is followed by another. */
  keepOpen?: boolean
}

interface TriggerProps {
  onClick?: (event: React.MouseEvent) => void
  'aria-haspopup'?: string
  'aria-expanded'?: boolean
  'aria-controls'?: string
}

export interface MenuProps {
  label: string
  trigger: ReactElement<TriggerProps>
  items: MenuItem[]
  align?: 'start' | 'end'
}

/** Clone the trigger to open a list of actions; arrows move, Enter selects, Esc or outside click closes. */
export function Menu({ label, trigger, items, align = 'end' }: MenuProps) {
  const [open, setOpen] = useState(false)
  const presence = usePresence(open, '--dur-fast')
  const rootRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const menuId = useId()

  const close = useCallback(() => setOpen(false), [])

  // Measure the list once it is open and slide it back inside the window if an edge is cut off.
  // The nudge is written straight to the element: it is a measurement of the page, not app state.
  useLayoutEffect(() => {
    const list = listRef.current
    if (!open || !list) return
    list.style.transform = ''
    const rect = list.getBoundingClientRect()
    // The list may be mid-entrance, scaled from its anchored corner: take the unscaled width and
    // the anchored edge, which the scaling does not move.
    const width = list.offsetWidth || rect.width
    const left = align === 'end' ? rect.right - width : rect.left
    const right = left + width
    const margin = 8
    let dx = 0
    if (right > window.innerWidth - margin) dx = window.innerWidth - margin - right
    if (left + dx < margin) dx = margin - left
    list.style.transform = dx ? `translateX(${dx}px)` : ''
  }, [open, align])

  useEffect(() => {
    if (!open) return
    const onDown = (event: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) close()
    }
    // Escape closes the menu wherever the focus is. With the focus inside, the root's own key
    // handler runs first, returns the focus to the trigger and stops the event before it gets here.
    // The key is marked handled, so a page or dialog listening for Escape (the reader goes back on
    // it) does not act on the same press.
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.preventDefault()
      close()
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    // Focus the first enabled item so the keyboard can take over at once.
    listRef.current?.querySelector<HTMLButtonElement>('button:not([aria-disabled="true"])')?.focus()
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open, close])

  const onKeyDown = (event: React.KeyboardEvent) => {
    const buttons = Array.from(listRef.current?.querySelectorAll<HTMLButtonElement>('button') ?? [])
    const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
    if (event.key === 'Escape') {
      event.stopPropagation()
      close()
      rootRef.current?.querySelector<HTMLElement>('[aria-haspopup]')?.focus()
    } else if (event.key === 'ArrowDown') {
      event.preventDefault()
      buttons[(index + 1) % buttons.length]?.focus()
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      buttons[(index - 1 + buttons.length) % buttons.length]?.focus()
    }
  }

  const triggerEl = cloneElement(trigger, {
    onClick: (event: React.MouseEvent) => {
      trigger.props.onClick?.(event)
      setOpen((value) => !value)
    },
    'aria-haspopup': 'menu',
    'aria-expanded': open,
    'aria-controls': open ? menuId : undefined,
  })

  return (
    <div className="r-menu" ref={rootRef} onKeyDown={onKeyDown}>
      {triggerEl}
      {presence.mounted && (
        <ul
          className={`r-menu__list r-menu__list--${align}`}
          role="menu"
          aria-label={label}
          id={menuId}
          ref={listRef}
          data-state={presence.state}
          inert={!open}
        >
          {items.map((item) => {
            if (item.kind === 'heading') {
              return (
                <li key={item.id} role="presentation" className="r-menu__heading">
                  {item.label}
                </li>
              )
            }
            if (item.kind === 'note') {
              return (
                <li key={item.id} role="presentation" className="r-menu__note">
                  {item.label}
                </li>
              )
            }
            const radio = item.kind === 'radio'
            return (
              <li key={item.id} role="none">
                <button
                  type="button"
                  role={radio ? 'menuitemradio' : 'menuitem'}
                  aria-checked={radio ? !!item.checked : undefined}
                  className="r-menu__item"
                  aria-disabled={item.disabled ? 'true' : undefined}
                  onClick={() => {
                    if (item.disabled) return
                    if (!item.keepOpen) close()
                    item.onSelect()
                  }}
                >
                  {item.icon}
                  <span className="r-menu__label">{item.label}</span>
                  {item.checked && <IconSelected size={14} className="r-menu__check" label={radio ? undefined : 'selected'} />}
                  {item.hint && !item.checked && <span className="r-menu__hint">{item.hint}</span>}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
