import { useEffect, useState } from "react";

export type ViewportMode = "desktop" | "mobile";

const DESKTOP_BREAKPOINT_PX = 768;
const DESKTOP_MEDIA_QUERY = `(min-width: ${DESKTOP_BREAKPOINT_PX}px)`;

function getViewportMode(): ViewportMode {
  if (typeof window.matchMedia === "function") {
    return window.matchMedia(DESKTOP_MEDIA_QUERY).matches ? "desktop" : "mobile";
  }
  return window.innerWidth >= DESKTOP_BREAKPOINT_PX ? "desktop" : "mobile";
}

export function useViewportMode(): ViewportMode {
  const [viewportMode, setViewportMode] = useState<ViewportMode>(getViewportMode);

  useEffect(() => {
    if (typeof window.matchMedia === "function") {
      const mediaQueryList = window.matchMedia(DESKTOP_MEDIA_QUERY);
      const handleChange = (event: MediaQueryListEvent) => {
        setViewportMode(event.matches ? "desktop" : "mobile");
      };

      setViewportMode(mediaQueryList.matches ? "desktop" : "mobile");
      mediaQueryList.addEventListener("change", handleChange);
      return () => {
        mediaQueryList.removeEventListener("change", handleChange);
      };
    }

    const handleResize = () => {
      setViewportMode(window.innerWidth >= DESKTOP_BREAKPOINT_PX ? "desktop" : "mobile");
    };

    handleResize();
    window.addEventListener("resize", handleResize);
    return () => {
      window.removeEventListener("resize", handleResize);
    };
  }, []);

  return viewportMode;
}
