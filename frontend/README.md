# The Spyglass page

The React interface that the service shows at `http://127.0.0.1:7777/`. The app is in `src/radar/`:

- `shell/` is the frame with the side panel, `pages/`, `today/`, `feed/` and `reader/` are the pages;
- `ui/` holds the shared parts and `tokens.css`, the sizes and colour roles every style uses. The colours
  come from the common look in `../src/spyglass_service/look/look.css`;
- `api/` talks to the service, and `mock/` replaces it with invented data when the address ends in `?mock=1`.

```
npm ci
npm run dev      # development server with hot reload
npm test         # tests
npm run lint     # ESLint
npm run build    # type check and build into dist/
```

`dist/` is part of the repository, because the plugin is installed without Node: commit it with every
change to the page. The checks on GitHub build the page again and stop when the two differ.
