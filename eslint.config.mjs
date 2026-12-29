// The dashboard's script and the web app's, linted in CI with ESLint's own rules only (no plugins, nothing
// installed in the project). The dashboard runs with the data the server puts in window.__JSA__ and
// window.__I18N__; the web app's page talks to its worker, which runs Pyodide.
const browser = Object.fromEntries([
  "window", "document", "location", "localStorage", "navigator", "fetch", "URLSearchParams", "console",
  "setTimeout", "clearTimeout", "requestAnimationFrame", "matchMedia", "Intl", "Blob", "URL", "history",
  "HTMLElement", "Event", "KeyboardEvent", "getComputedStyle", "CSS", "structuredClone", "alert", "confirm",
  "Option", "setInterval", "clearInterval",
].map((name) => [name, "readonly"]));
const app = Object.fromEntries([
  ...Object.keys(browser), "Worker", "MutationObserver", "Node", "DataTransfer", "performance", "TextEncoder",
  "HTMLDialogElement", "FileReader", "ResizeObserver", "File", "Response", "Path2D", "DecompressionStream", "caches",
].map((name) => [name, "readonly"]));
const worker = Object.fromEntries([
  "self", "fetch", "URL", "Request", "Response", "XMLHttpRequest", "console", "setTimeout", "clearTimeout",
  "performance", "Uint8Array", "TextDecoder", "TextEncoder",
].map((name) => [name, "readonly"]));
const node = Object.fromEntries([
  "process", "console", "Buffer", "URL", "setTimeout", "window", "document", "localStorage", "XMLHttpRequest",
  "WebSocket", "fetch",
].map((name) => [name, "readonly"]));
const rules = {
  "no-undef": "error",
  "no-unused-vars": ["error", { args: "none" }],
  "no-redeclare": "error",
  "no-dupe-keys": "error",
  "no-unreachable": "error",
  "eqeqeq": ["error", "smart"],
  "no-var": "error",
  "prefer-const": "error",
};

export default [
  {
    files: ["jsa/assets/*.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: browser },
    rules,
  },
  {
    files: ["docs/app/app.js", "docs/app/i18n.js", "docs/app/map.js", "docs/app/routes.js", "docs/app/ticket.js", "docs/app/plan.js", "docs/app/money.js", "docs/app/interview.js", "docs/app/resume.js", "docs/app/phone.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: app },
    rules,
  },
  {
    files: ["docs/dove/where.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...app, Image: "readonly", addEventListener: "readonly" } },
    rules,
  },
  {
    files: ["docs/app/sw.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: { ...worker, caches: "readonly" } },
    rules,
  },
  {
    files: ["docs/app/worker.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "module", globals: worker },
    rules,
  },
  {
    // The browser test: Node, and page code that Playwright runs in the page or the worker.
    files: ["tests/web/*.mjs"],
    languageOptions: { ecmaVersion: 2022, sourceType: "module", globals: node },
    rules,
  },
];
