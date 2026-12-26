import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useViewportMode } from "@/features/shell/use-viewport-mode";

const DESKTOP_MEDIA_QUERY = "(min-width: 768px)";

type ChangeListener = (event: MediaQueryListEvent) => void;

function createMockMatchMedia(initialWidth: number) {
  let width = initialWidth;
  const listeners = new Set<ChangeListener>();

  const mediaQueryList = {
    get matches(): boolean {
      return width >= 768;
    },
    media: DESKTOP_MEDIA_QUERY,
    onchange: null,
    addEventListener: vi.fn((type: string, listener: EventListenerOrEventListenerObject) => {
      if (type === "change" && typeof listener === "function") {
        listeners.add(listener as ChangeListener);
      }
    }),
    removeEventListener: vi.fn((type: string, listener: EventListenerOrEventListenerObject) => {
      if (type === "change" && typeof listener === "function") {
        listeners.delete(listener as ChangeListener);
      }
    }),
    addListener: vi.fn(),
    removeListener: vi.fn(),
    dispatchEvent: vi.fn(() => true),
  } as unknown as MediaQueryList;

  const matchMedia = vi.fn((query: string) => {
    expect(query).toBe(DESKTOP_MEDIA_QUERY);
    return mediaQueryList;
  });

  function setWidth(nextWidth: number) {
    width = nextWidth;
    const event = {
      matches: nextWidth >= 768,
      media: DESKTOP_MEDIA_QUERY,
    } as MediaQueryListEvent;
    for (const listener of listeners) {
      listener(event);
    }
  }

  return { matchMedia, mediaQueryList, listeners, setWidth };
}

function setInnerWidth(width: number) {
  Object.defineProperty(window, "innerWidth", {
    configurable: true,
    writable: true,
    value: width,
  });
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  setInnerWidth(1024);
});

describe("useViewportMode", () => {
  it("returns mobile at 767px width when matchMedia is available", () => {
    const mock = createMockMatchMedia(767);
    vi.stubGlobal("matchMedia", mock.matchMedia);

    const { result } = renderHook(() => useViewportMode());

    expect(result.current).toBe("mobile");
    expect(mock.matchMedia).toHaveBeenCalledWith(DESKTOP_MEDIA_QUERY);
  });

  it("returns desktop at 768px width when matchMedia is available", () => {
    const mock = createMockMatchMedia(768);
    vi.stubGlobal("matchMedia", mock.matchMedia);

    const { result } = renderHook(() => useViewportMode());

    expect(result.current).toBe("desktop");
    expect(mock.matchMedia).toHaveBeenCalledWith(DESKTOP_MEDIA_QUERY);
  });

  it("updates dynamically on matchMedia change events and removes the listener on unmount", () => {
    const mock = createMockMatchMedia(768);
    vi.stubGlobal("matchMedia", mock.matchMedia);

    const { result, unmount } = renderHook(() => useViewportMode());
    expect(result.current).toBe("desktop");
    expect(mock.mediaQueryList.addEventListener).toHaveBeenCalledWith(
      "change",
      expect.any(Function),
    );
    expect(mock.listeners.size).toBe(1);

    act(() => {
      mock.setWidth(767);
    });
    expect(result.current).toBe("mobile");

    act(() => {
      mock.setWidth(768);
    });
    expect(result.current).toBe("desktop");

    unmount();
    expect(mock.mediaQueryList.removeEventListener).toHaveBeenCalledWith(
      "change",
      expect.any(Function),
    );
    expect(mock.listeners.size).toBe(0);
  });

  it("falls back to window.innerWidth and resize events when matchMedia is absent, cleaning up on unmount", () => {
    vi.stubGlobal("matchMedia", undefined);
    const removeEventListenerSpy = vi.spyOn(window, "removeEventListener");

    setInnerWidth(767);
    const { result, unmount } = renderHook(() => useViewportMode());
    expect(result.current).toBe("mobile");

    act(() => {
      setInnerWidth(768);
      window.dispatchEvent(new Event("resize"));
    });
    expect(result.current).toBe("desktop");

    act(() => {
      setInnerWidth(320);
      window.dispatchEvent(new Event("resize"));
    });
    expect(result.current).toBe("mobile");

    unmount();
    expect(removeEventListenerSpy).toHaveBeenCalledWith("resize", expect.any(Function));
  });
});
