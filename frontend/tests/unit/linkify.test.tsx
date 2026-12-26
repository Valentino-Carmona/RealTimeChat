import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { linkifyPlainText } from "@/features/messaging/linkify";

function renderBody(text: string) {
  return render(<p data-testid="msg-body">{linkifyPlainText(text)}</p>);
}

describe("linkifyPlainText", () => {
  it("renders explicit http and https URLs as safe external links", () => {
    renderBody("Visit https://example.com and http://test.org/path?a=1&b=2#top");
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(2);

    expect(links[0]!.getAttribute("href")).toBe("https://example.com");
    expect(links[0]!.textContent).toBe("https://example.com");
    expect(links[0]!.getAttribute("target")).toBe("_blank");
    expect(links[0]!.getAttribute("rel")).toBe("noopener noreferrer");

    expect(links[1]!.getAttribute("href")).toBe("http://test.org/path?a=1&b=2#top");
    expect(links[1]!.textContent).toBe("http://test.org/path?a=1&b=2#top");
    expect(links[1]!.getAttribute("target")).toBe("_blank");
    expect(links[1]!.getAttribute("rel")).toBe("noopener noreferrer");
  });

  it("strips trailing sentence punctuation and unmatched closing brackets from links", () => {
    renderBody("See (https://example.com/page), https://example.org/two; and https://a.com/x'!");
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(3);
    expect(links[0]!.getAttribute("href")).toBe("https://example.com/page");
    expect(links[1]!.getAttribute("href")).toBe("https://example.org/two");
    expect(links[2]!.getAttribute("href")).toBe("https://a.com/x");

    const body = screen.getByTestId("msg-body");
    expect(body.textContent).toBe(
      "See (https://example.com/page), https://example.org/two; and https://a.com/x'!",
    );
  });

  it("preserves balanced parentheses inside URLs", () => {
    const wikiUrl = "https://en.wikipedia.org/wiki/Foo_(bar)";
    renderBody(`Read ${wikiUrl}.`);
    const link = screen.getByRole("link");
    expect(link.getAttribute("href")).toBe(wikiUrl);
    expect(link.textContent).toBe(wikiUrl);
    expect(screen.getByTestId("msg-body").textContent).toBe(`Read ${wikiUrl}.`);
  });

  it("keeps formatting characters strictly literal with zero formatting elements", () => {
    const raw = "*hello* _italic_ ~strike~ `code` # title";
    const { container } = renderBody(raw);
    expect(screen.getByTestId("msg-body").textContent).toBe(raw);
    expect(container.querySelector("strong, em, del, code, h1, h2, h3")).toBeNull();
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("keeps bare www and bare domains as inert plain text", () => {
    renderBody("Try www.example.com or example.com or docs.example.org/guide");
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(screen.getByTestId("msg-body").textContent).toBe(
      "Try www.example.com or example.com or docs.example.org/guide",
    );
  });

  it("keeps unsafe schemes as inert plain text", () => {
    renderBody(
      "Ignore javascript:alert(1) and data:text/html,<script>alert(1)</script> and vbscript:msgbox(1)",
    );
    expect(screen.queryAllByRole("link")).toHaveLength(0);
  });

  it("renders image and video URLs strictly as links with zero media embeds or previews", () => {
    const { container } = renderBody(
      "https://cdn.example.com/photo.png https://cdn.example.com/clip.mp4",
    );
    const links = screen.getAllByRole("link");
    expect(links).toHaveLength(2);
    expect(container.querySelector("img, video, iframe, audio")).toBeNull();
  });
});
