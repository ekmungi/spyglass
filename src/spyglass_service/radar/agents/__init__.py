"""Page agents: a model given one page's instruction file and that page's actions, run in a loop.

The model answers in words and may add one marked block that asks for actions or offers a proposal
(`protocol`). Spyglass runs the actions itself, only those on the agent's list (`definitions`,
`loop`), and writes a proposal's items only when the reader chooses them (`proposals`).
Conversations are stored per agent (`conversations`). `standin` is a scripted engine for tests
and for the evaluation runner.
"""
