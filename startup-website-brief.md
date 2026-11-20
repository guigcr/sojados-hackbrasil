# Eventline website implementation brief

Build an English institutional landing page for prediction market research teams, with an interactive product demonstration. Eventline is a provisional brand name.

## Stack

Use Astro with static output and reusable components. Use Tailwind CSS v4 through its Vite plugin. Define colors, fonts, and design tokens in `src/styles/global.css` using `@theme`. Host fonts through Fontsource. Use browser JavaScript only for the interactive research workspace.

## Design

Use warm off-white, restrained deep green, Instrument Serif display text, and DM Sans body text. Preserve generous spacing, responsive layouts, accessible controls, visible keyboard focus, and reduced-motion preferences.

## Content and interactions

Include product explanation, methodology, pilot scope, FAQ, and a demo CTA. Clearly identify fictional contracts and prices. Support relationship filtering, rule inspection, scenario calculations, and CSV export. Avoid invented customer endorsements, pricing, and live-data claims.

## Deployment

Build with `npm run build`. Deploy `dist` to Vercel or Cloudflare Pages using Node 22.12 or newer. Configure the final domain before adding canonical URLs and sitemap generation.

## Future integrations

Choose and configure a waitlist provider before displaying a submission form. Add analytics only after choosing a provider and supplying the deployment configuration. Use Astro Content Collections if a blog is commissioned.

## Current boundaries

The workspace is a demonstration with curated fixtures and single-snapshot calculations. Live market ingestion, LLM extraction, historical replay, accounts, and production APIs require subsequent implementation.
