# Agent instructions — kazuhoshibuya.com

One static page, built by scripts/build.py from the LinkedIn text and src/, tested, and deployed to Cloudflare by GitHub Actions on every push to main. Read README.md first.

- Never edit public/index.html or public/_headers by hand; change src/ or the build, then rebuild.
- The page text comes from the LinkedIn text, which is owned elsewhere: wording changes go there, not here.
- Run `npm run check` (lint, unit, HTML, browser, accessibility) before every commit; it must pass.
- This repo is public: no personal data, local paths or work identifiers in any file.
- Changes reach main only through a pull request with the "check" status passing; merging deploys the site, so open and merge a PR only when he asks.
