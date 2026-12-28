import { useEffect, useState } from "react";

export const FINE_HOVER_MEDIA_QUERY = "(hover: hover) and (pointer: fine)";

function getSupportsFineHover(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return true;
  }
  return window.matchMedia(FINE_HOVER_MEDIA_QUERY).matches;
}

export function useFineHoverPointer(): boolean {
  const [supportsFineHover, setSupportsFineHover] = useState<boolean>(getSupportsFineHover);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }
    const mediaQueryList = window.matchMedia(FINE_HOVER_MEDIA_QUERY);
    const handleChange = (event: MediaQueryListEvent) => {
      setSupportsFineHover(event.matches);
    };

    setSupportsFineHover(mediaQueryList.matches);
    mediaQueryList.addEventListener("change", handleChange);
    return () => {
      mediaQueryList.removeEventListener("change", handleChange);
    };
  }, []);

  return supportsFineHover;
}
