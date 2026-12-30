/** Friendly names for generated schema types used across the app. */
import type { components } from "./schema";

type Schemas = components["schemas"];

export type Stage = Schemas["Stage"];
export type MortgageType = Schemas["MortgageType"];
export type CaseRow = Schemas["CaseRowResponse"];
export type DueCase = Schemas["DueCaseResponse"];
