# TenantForge design review

## What the first pass missed

The previous review emphasized whether a reviewer could complete a task. The heuristic score and automated checks answered useful questions about usability. Neither measured whether the page looked distinctive.

The original brief described the signed-in queue in detail. It gave the public page a headline and a small repeated checkmark. Each concept explored a different dashboard arrangement, leaving the central image, typography and storytelling largely undecided. The resulting artwork could have advertised almost any approval product.

The [Neo Mirai reference](https://impeccable.style/neo-mirai/) carries its future Tokyo setting through the conference program. The supplied examples use the same approach in different media. A print shop uses overprinted shapes. A darkroom uses amber light throughout its tools. The useful constraint is to carry one idea through the whole experience.

## Public page

A railway travel poster introduces the two paths a project can take. The locomotive, winged monogram, condensed lettering and timetable share the same visual vocabulary. A visitor can switch between $2,400 and $12,400, observe the review path change and decide the same sample project. Resetting the demo leaves authenticated data untouched.

Use the original AI-generated railway illustration in public/express.png as decorative artwork. Keep the title, links, amount controls and route labels in HTML. On narrow screens the train moves below the text so controls remain readable.

## Workspace

Reserve Anton for the wordmark, titles and summary amount. Use Barlow Condensed for navigation and timetable headings, Manrope for instructions and IBM Plex Mono for amounts and identifiers. Petrol ink, ivory paper and vermilion signals repeat across the account screens and review queue. Keep written status labels and icons alongside color.

Only the public page gets a full poster. The signed-in workspace gives priority to budget comparison, reviewer eligibility and the decision record. Reviewers can inspect the rationale and prior reviewer before confirming.

## Verification

Compare rendered screenshots at desktop and phone sizes. Check headline contrast against the art, the train crop, navigation, keyboard focus, both sample routes and the real confirmation flow. Run the browser suite and Impeccable detector after visual changes. Automated checks cannot judge art direction or replace manual assistive technology testing.
