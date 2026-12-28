import type { ReactNode } from "react";

const URL_CANDIDATE_REGEX = /https?:\/\/[^\s<>]+/gi;
const TRAILING_PUNCTUATION = new Set([".", ",", "!", "?", ";", ":", "'", '"']);
const MATCHING_OPEN_BRACKET: Record<string, string> = {
  ")": "(",
  "]": "[",
  "}": "{",
};

function countOccurrences(text: string, char: string): number {
  let count = 0;
  for (let i = 0; i < text.length; i += 1) {
    if (text[i] === char) {
      count += 1;
    }
  }
  return count;
}

function splitTrailingPunctuation(rawUrl: string): { url: string; trailing: string } {
  let url = rawUrl;
  let trailing = "";

  while (url.length > 0) {
    const lastChar = url[url.length - 1]!;
    if (TRAILING_PUNCTUATION.has(lastChar)) {
      url = url.slice(0, -1);
      trailing = lastChar + trailing;
      continue;
    }

    const openBracket = MATCHING_OPEN_BRACKET[lastChar];
    if (openBracket) {
      const openCount = countOccurrences(url, openBracket);
      const closeCount = countOccurrences(url, lastChar);
      if (closeCount > openCount) {
        url = url.slice(0, -1);
        trailing = lastChar + trailing;
        continue;
      }
    }

    break;
  }

  return { url, trailing };
}

function isSafeHttpUrl(candidate: string): boolean {
  try {
    const parsed = new URL(candidate);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function highlightLiteralMatches(segment: string, query: string, keyPrefix: string): ReactNode[] {
  const lowerQuery = query.toLowerCase();
  if (!lowerQuery) {
    return [segment];
  }

  const lowerSegment = segment.toLowerCase();
  const nodes: ReactNode[] = [];
  let cursor = 0;
  let matchIndex = lowerSegment.indexOf(lowerQuery, cursor);

  while (matchIndex !== -1) {
    if (matchIndex > cursor) {
      nodes.push(segment.slice(cursor, matchIndex));
    }
    const endIndex = matchIndex + query.length;
    nodes.push(
      <mark
        key={`${keyPrefix}-m-${matchIndex}`}
        data-search-match="true"
        className="rounded-[2px] bg-[var(--search-highlight)] px-0.5 text-[var(--search-highlight-foreground)]"
      >
        {segment.slice(matchIndex, endIndex)}
      </mark>,
    );
    cursor = endIndex;
    matchIndex = lowerSegment.indexOf(lowerQuery, cursor);
  }

  if (cursor < segment.length) {
    nodes.push(segment.slice(cursor));
  }

  return nodes;
}

export function linkifyPlainText(text: string, highlightQuery?: string): ReactNode[] {
  const trimmedQuery = highlightQuery?.trim() ?? "";
  const hasHighlight = trimmedQuery.length > 0;
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  URL_CANDIDATE_REGEX.lastIndex = 0;

  let match: RegExpExecArray | null = URL_CANDIDATE_REGEX.exec(text);
  while (match !== null) {
    const matchStart = match.index;
    const rawMatch = match[0];

    if (matchStart > lastIndex) {
      const plain = text.slice(lastIndex, matchStart);
      if (hasHighlight) {
        nodes.push(...highlightLiteralMatches(plain, trimmedQuery, `t-${lastIndex}`));
      } else {
        nodes.push(plain);
      }
    }

    const { url, trailing } = splitTrailingPunctuation(rawMatch);

    if (url.length > 0 && isSafeHttpUrl(url)) {
      nodes.push(
        <a
          key={`link-${matchStart}`}
          href={url}
          target="_blank"
          rel="noopener noreferrer"
          className="underline decoration-current underline-offset-2 [overflow-wrap:anywhere] focus-visible:rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
        >
          {hasHighlight ? highlightLiteralMatches(url, trimmedQuery, `u-${matchStart}`) : url}
        </a>,
      );
      if (trailing.length > 0) {
        if (hasHighlight) {
          nodes.push(
            ...highlightLiteralMatches(trailing, trimmedQuery, `tr-${matchStart}`),
          );
        } else {
          nodes.push(trailing);
        }
      }
    } else if (hasHighlight) {
      nodes.push(...highlightLiteralMatches(rawMatch, trimmedQuery, `raw-${matchStart}`));
    } else {
      nodes.push(rawMatch);
    }

    lastIndex = matchStart + rawMatch.length;
    match = URL_CANDIDATE_REGEX.exec(text);
  }

  if (lastIndex < text.length) {
    const tail = text.slice(lastIndex);
    if (hasHighlight) {
      nodes.push(...highlightLiteralMatches(tail, trimmedQuery, `tail-${lastIndex}`));
    } else {
      nodes.push(tail);
    }
  }

  return nodes;
}
