import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "node_modules", "src/api/schema.d.ts"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.recommended],
    files: ["**/*.{ts,tsx}"],
    languageOptions: { ecmaVersion: 2022, globals: globals.browser },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      // The UI reads only from the API through src/api/client.ts (CLAUDE.md §10).
      "no-restricted-globals": ["error", { name: "fetch", message: "Use the typed client in src/api/client.ts" }],
    },
  },
  {
    files: ["src/api/client.ts", "src/test/**", "**/*.test.{ts,tsx}"],
    rules: { "no-restricted-globals": "off" },
  },
);
