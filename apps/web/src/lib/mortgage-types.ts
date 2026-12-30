import type { MortgageType } from "@/api/types";

/** How each mortgage type reads on screen (sentence case, no jargon codes). */
export const MORTGAGE_TYPE_LABELS: Record<MortgageType, string> = {
  ftb: "First-time buyer",
  home_mover: "Home mover",
  remortgage: "Remortgage",
  further_advance: "Further advance",
  btl_purchase: "BTL purchase",
  btl_remortgage: "BTL remortgage",
};
