// Tests for the engine menu of the assistants' chat: what the control says, what the menu lists, how a
// choice is made and how the keyboard and a screen reader use it. The engines are plain data here.
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Engine } from '../api/types'
import { EngineMenu, type EngineMenuProps } from './EngineMenu'

afterEach(cleanup)

const engine = (over: Partial<Engine> & Pick<Engine, 'id' | 'label'>): Engine => ({
  kind: 'api', available: true, reason: null, models: [], default_model: null, ...over,
})
const ENGINES: Engine[] = [
  engine({ id: 'claude_code', label: 'Claude Code (your subscription)', models: [{ id: 'sonnet', label: 'Sonnet' }, { id: 'opus', label: 'Opus' }], default_model: 'sonnet' }),
  engine({ id: 'gemini', label: 'Gemini', models: [{ id: 'flash', label: 'Flash' }, { id: 'pro', label: 'Pro' }], default_model: 'flash' }),
  engine({ id: 'openai', label: 'OpenAI', available: false, reason: 'No key', models: [{ id: 'gpt', label: 'GPT' }], default_model: 'gpt' }),
]

function setup(over: Partial<EngineMenuProps> = {}) {
  const props: EngineMenuProps = {
    engines: ENGINES,
    choice: { engine: 'claude_code', model: 'sonnet' },
    onChoose: vi.fn(),
    onSetUp: vi.fn(),
    ...over,
  }
  render(<EngineMenu {...props} />)
  return props
}
const trigger = () => screen.getByRole('button', { name: /AI engine/ })
const open = () => fireEvent.click(trigger())

describe('EngineMenu control', () => {
  it('shows the engine in use with its model, as a button that opens a menu', () => {
    setup()
    expect(trigger()).toHaveTextContent('Claude Code · Sonnet')
    expect(trigger()).toHaveAttribute('aria-haspopup', 'menu')
    expect(trigger()).toHaveAttribute('aria-expanded', 'false')
    open()
    expect(trigger()).toHaveAttribute('aria-expanded', 'true')
  })

  it('says that no engine is set up, with a way to Settings, when there is none', () => {
    const props = setup({ engines: [ENGINES[2]], choice: null })
    expect(screen.queryByRole('button', { name: /AI engine/ })).toBeNull()
    expect(screen.getByText('No AI engine is set up.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Set one up' }))
    expect(props.onSetUp).toHaveBeenCalled()
  })

  it('is disabled while an answer is being written', () => {
    setup({ disabled: true })
    expect(trigger()).toBeDisabled()
    open()
    expect(screen.queryByRole('menu')).toBeNull()
  })
})

describe('EngineMenu list', () => {
  it('lists the engines that are set up, and not the ones that are not', () => {
    setup()
    open()
    const menu = screen.getByRole('menu')
    expect(within(menu).getByRole('menuitemradio', { name: 'Claude Code' })).toBeInTheDocument()
    expect(within(menu).getByRole('menuitemradio', { name: 'Gemini' })).toBeInTheDocument()
    expect(within(menu).queryByText('OpenAI')).toBeNull()
  })

  it('shows the models of the chosen engine only, with the chosen entries marked', () => {
    setup()
    open()
    expect(screen.getByRole('menuitemradio', { name: 'Claude Code' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('menuitemradio', { name: 'Gemini' })).toHaveAttribute('aria-checked', 'false')
    expect(screen.getByRole('menuitemradio', { name: 'Sonnet' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('menuitemradio', { name: 'Opus' })).toHaveAttribute('aria-checked', 'false')
    expect(screen.queryByRole('menuitemradio', { name: 'Flash' })).toBeNull()
  })

  it('ends with the way to set up another engine and the sentence that this is the same setting', () => {
    const props = setup({ footnote: 'This is the same setting as The assistant in Settings.' })
    open()
    expect(screen.getByText('This is the same setting as The assistant in Settings.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('menuitem', { name: 'Set up another engine' }))
    expect(props.onSetUp).toHaveBeenCalled()
    expect(trigger()).toHaveAttribute('aria-expanded', 'false')
  })

  it('leaves out the sentence when none is given', () => {
    setup()
    open()
    expect(screen.queryByText(/same setting/)).toBeNull()
  })
})

describe('EngineMenu choices', () => {
  it('choosing another engine passes its own default model and keeps the menu open for the model', () => {
    const props = setup()
    open()
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Gemini' }))
    expect(props.onChoose).toHaveBeenCalledWith({ engine: 'gemini', model: 'flash' })
    expect(trigger()).toHaveAttribute('aria-expanded', 'true')
  })

  it('choosing a model keeps the engine and closes the menu', () => {
    const props = setup()
    open()
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Opus' }))
    expect(props.onChoose).toHaveBeenCalledWith({ engine: 'claude_code', model: 'opus' })
    expect(trigger()).toHaveAttribute('aria-expanded', 'false')
  })

  it('does nothing when the engine in use is chosen again', () => {
    const props = setup()
    open()
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Claude Code' }))
    expect(props.onChoose).not.toHaveBeenCalled()
  })

  it('does not take a second choice while one is being saved', () => {
    const props = setup({ busy: true })
    open()
    fireEvent.click(screen.getByRole('menuitemradio', { name: 'Opus' }))
    expect(props.onChoose).not.toHaveBeenCalled()
  })

  it('asks for a fresh list of engines each time it opens', () => {
    const onOpen = vi.fn()
    setup({ onOpen })
    open()
    expect(onOpen).toHaveBeenCalledTimes(1)
  })
})

describe('EngineMenu keyboard', () => {
  it('closes on Escape and gives the focus back to the control', () => {
    setup()
    open()
    fireEvent.keyDown(screen.getByRole('menuitemradio', { name: 'Gemini' }), { key: 'Escape' })
    expect(trigger()).toHaveAttribute('aria-expanded', 'false')
    expect(trigger()).toHaveFocus()
  })

  it('closes on a click outside', () => {
    setup()
    open()
    fireEvent.mouseDown(document.body)
    expect(trigger()).toHaveAttribute('aria-expanded', 'false')
  })

  it('moves between the entries with the arrow keys', () => {
    setup()
    open()
    const first = screen.getByRole('menuitemradio', { name: 'Claude Code' })
    expect(first).toHaveFocus()
    fireEvent.keyDown(first, { key: 'ArrowDown' })
    expect(screen.getByRole('menuitemradio', { name: 'Gemini' })).toHaveFocus()
    fireEvent.keyDown(screen.getByRole('menuitemradio', { name: 'Gemini' }), { key: 'ArrowUp' })
    expect(first).toHaveFocus()
  })
})
