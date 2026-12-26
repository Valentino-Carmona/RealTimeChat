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

export function linkifyPlainText(text: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let lastIndex = 0;
  URL_CANDIDATE_REGEX.lastIndex = 0;

  let match: RegExpExecArray | null = URL_CANDIDATE_REGEX.exec(text);
  while (match !== null) {
    const matchStart = match.index;
    const rawMatch = match[0];

    if (matchStart > lastIndex) {
      nodes.push(text.slice(lastIndex, matchStart));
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
          {url}
        </a>,
      );
      if (trailing.length > 0) {
        nodes.push(trailing);
      }
    } else {
      nodes.push(rawMatch);
    }

    lastIndex = matchStart + rawMatch.length;
    match = URL_CANDIDATE_REGEX.exec(text);
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}
