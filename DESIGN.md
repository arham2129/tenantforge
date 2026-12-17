# Blueprint

## Visual direction
Three directions explored the same approval queue. Ledger emphasized financial reporting, Focus put one proposal at a time in view, and Blueprint made the amount and review stage comparable across projects. Blueprint won because reviewers can scan the queue before committing to a decision. The detail drawer borrows Focus’s single-project view.

## Colors
Use navy #111D39 text on white paper over #F5F7FC. Cobalt #214DEF marks the primary action, selected controls and the pending share of budget. Green, red and amber pair with icons and written statuses. Use the dark theme variables in [style.css](src/style.css) for all controls.

## Typography
Manrope carries headings, labels and tabular amounts. IBM Plex Mono identifies metadata and request numbers. Both fonts ship with the app.

## Layout and spacing
Keep the workspace name above the page title. Align amounts to the right. On phones keep the amount and project together, place the author and status below, and retain the chevron. Use the layered check illustration on the landing page and budget summary only.

## Components
The public demo and authenticated queue share the same request list. The demo can be reset. Real decisions require confirmation. The review drawer pairs the rationale with the amount and shows each recorded reviewer and local decision time. Keep one keyboard stop per request.

## Review
The Impeccable heuristic assessment moved from 31/40 to 35/40 before the final attribution and mobile affordance fixes. This is a design judgment. The automated detector returned no findings for the frontend source and HTML. Browser checks cover 320 to 1440 pixels, both themes, and three account roles. Manual screen-reader testing and a multi-browser pass remain open.
