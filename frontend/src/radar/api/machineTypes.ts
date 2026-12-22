// Shapes of the routes that ask something of this computer (/machine/browsers, /machine/extension,
// /machine/first-start).

/** One installed browser that has an extensions page Spyglass can open. */
export interface ComputerBrowser {
  id: string
  name: string
}

/** The folder holding this Spyglass's copy of the browser extension; it may not exist yet. */
export interface ExtensionFolder {
  folder: string
}

/** What the first-start page needs (GET /machine/first-start). */
export interface FirstStart {
  /** True only on the very first start, when the data folder is still to be confirmed. */
  needed: boolean
  /** The data folder in use now, which the page offers as the suggestion. */
  data_dir: string
  /** The Obsidian vault already chosen, or null. */
  vault_path: string | null
}

/** The answer to saving the first-start choices (POST /machine/first-start). */
export interface FirstStartSaved {
  /** True when the data folder changed: Spyglass stops and starts again on the new folder. */
  restart: boolean
  data_dir: string
}

/** The body of POST /machine/first-start; an empty vault is sent as null. */
export interface FirstStartChoice {
  data_dir: string
  vault_path: string | null
}
