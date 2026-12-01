import { useEffect } from "react";
import { PRODUCT } from "./product.ts";

const APP = PRODUCT;

/** Sets the browser tab title. Screen readers read it when a page opens (WCAG 2.4.2). */
export function usePageTitle(title?: string) {
  useEffect(() => {
    document.title = title ? `${title} – ${APP}` : APP;
  }, [title]);
}
