import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "src/api/schema.d.ts"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [
      js.configs.recommended,
      ...tseslint.configs.strictTypeChecked,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
  },
  {
    rules: {
      // CLAUDE.md: AG Grid Community only.
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["ag-grid-enterprise", "ag-grid-enterprise/*", "@ag-grid-enterprise/*"],
              message: "AG Grid Community only (see CLAUDE.md).",
            },
          ],
        },
      ],
    },
  },
  {
    // shadcn/ui component files export variants next to the component.
    files: ["src/components/ui/**"],
    rules: { "react-refresh/only-export-components": "off" },
  },
);
