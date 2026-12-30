/**
 * AG Grid, Community edition only (CLAUDE.md: never ag-grid-enterprise; an
 * ESLint rule blocks importing it). Only the features we use are loaded,
 * which keeps the download small.
 */
import {
  CellStyleModule,
  ClientSideRowModelModule,
  ExternalFilterModule,
  ModuleRegistry,
  QuickFilterModule,
  RowApiModule,
  RowStyleModule,
  themeQuartz,
  ValidationModule,
} from "ag-grid-community";

ModuleRegistry.registerModules([
  ClientSideRowModelModule, // rows held in the browser (hundreds of cases at most)
  QuickFilterModule, // the search box
  ExternalFilterModule, // our Stage and Type dropdowns
  RowStyleModule, // dimming closed cases
  RowApiModule, // counting the rows left after filtering
  CellStyleModule, // lined-up digits in money columns
  // Explains misconfiguration in the console, in development only.
  ...(import.meta.env.DEV ? [ValidationModule] : []),
]);

/**
 * The grid in our design (CLAUDE.md, Design): the same colours, type and 40px
 * rows as the Needs action tables. Values repeat src/index.css because the
 * grid takes its theme in JavaScript.
 */
export const gridTheme = themeQuartz.withParams({
  browserColorScheme: "light",
  fontFamily: "'Geist Variable', ui-sans-serif, system-ui, sans-serif",
  fontSize: 13,
  headerFontSize: 12,
  headerFontWeight: 500,
  foregroundColor: "#191c19",
  textColor: "#191c19",
  backgroundColor: "#ffffff",
  headerBackgroundColor: "#f2f4ee",
  headerTextColor: "#404941",
  borderColor: "#dce3d9",
  rowBorder: { color: "#e7e9e3" },
  columnBorder: false,
  headerColumnBorder: false,
  wrapperBorder: true,
  wrapperBorderRadius: 8,
  rowHoverColor: "#f8faf4",
  selectedRowBackgroundColor: "#f8faf4",
  accentColor: "#14532d",
  rowHeight: 40,
  headerHeight: 36,
  spacing: 6,
  cellHorizontalPadding: 12,
});
