// What the "What is it for?" chips stand for: the areas ticked, or general. Kept apart from the component
// that draws the chips, which holds only the drawing.

export interface AreaChoiceValue {
  areas: string[]
  general: boolean
}

/** The patch the service takes for a choice: general, or the ticked areas in the order the page lists them. */
export function choiceToPatch(value: AreaChoiceValue, areas: ReadonlyArray<{ key: string }>): { general: true } | { areas: string[] } {
  if (value.general) return { general: true }
  return { areas: areas.map((area) => area.key).filter((key) => value.areas.includes(key)) }
}
