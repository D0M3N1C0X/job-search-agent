// The dashboard's script, linted in CI with ESLint's own rules only (no plugins, nothing installed in the
// project). The page runs in a browser with the data the server puts in window.__JSA__ and window.__I18N__.
const browser = Object.fromEntries([
  "window", "document", "location", "localStorage", "navigator", "fetch", "URLSearchParams", "console",
  "setTimeout", "clearTimeout", "requestAnimationFrame", "matchMedia", "Intl", "Blob", "URL", "history",
  "HTMLElement", "Event", "KeyboardEvent", "getComputedStyle", "CSS", "structuredClone", "alert", "confirm",
  "Option", "setInterval", "clearInterval",
].map((name) => [name, "readonly"]));

export default [
  {
    files: ["jsa/assets/*.js"],
    languageOptions: { ecmaVersion: 2022, sourceType: "script", globals: browser },
    rules: {
      "no-undef": "error",
      "no-unused-vars": ["error", { args: "none" }],
      "no-redeclare": "error",
      "no-dupe-keys": "error",
      "no-unreachable": "error",
      "eqeqeq": ["error", "smart"],
      "no-var": "error",
      "prefer-const": "error",
    },
  },
];
