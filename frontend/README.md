# War Council: frontend

React, Vite, TypeScript, Tailwind and shadcn/ui. The app is the War Room for a Clash of Clans player: scout a base, plan the attack, read the Attack Blueprint.

```
npm install
npm run dev      # http://localhost:5173, /api and /ws are proxied to the backend on port 8000
npm run build    # type-check and production build
npm run lint
```

- Design tokens (colours, radius, spacing, type, motion) live in `src/styles/tokens.css`. Components use the variables, never raw values. See `../design/tokens.md`.
- Screens: Scout review, War Room, Attack Blueprint, Village, War targets, Roast my base, and the Judge view drawer in the top bar.
- Visual QA: `npm run snap` saves screenshots to `../qa/` (not committed).
