# DriftWatch interface review

Use this workflow when changing a screen, navigation item or chart. The editable [Figma overview](https://www.figma.com/design/2pGJS50IKzDD41r2oKA1M8?node-id=1-2) defines the desktop composition. Its numbers are illustrations. Runtime values come from the API.

1. Identify the action a user must take and the roles allowed to perform it. Check the endpoint and its server-side permission before adding controls.
2. Reuse the layout, typography and color tokens in frontend/src/style.css. Inter, the teal primary action, 232 px navigation, white surfaces and generous spacing establish the light theme. Use the theme variables for dark mode. Pair status colors with text.
3. Define the response shape in frontend/src/shared.tsx. Preserve missing values as unknown. Never graph a missing score as zero. Include measurement units, the model version and the window where they affect the decision.
4. Build and test against the local service. Inspect routing, empty windows, delayed labels, access errors, and failed requests. Controls that change a deployed version require an explicit decision.
5. Run npm ci and npm run build from frontend. Run the browser flow in tests/browser_flow.py against a new disposable seeded instance. Verify the overview, navigation, table scrolling, chart labels and light and dark themes at 1440 and 390 px. Review the console. Resolve any layout overflow or lost controls before release.
6. Keep the compiled frontend/dist with a downloadable release. Record which tests ran and which integrations still need a live service.
