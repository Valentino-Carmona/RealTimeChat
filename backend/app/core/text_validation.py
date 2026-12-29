from __future__ import annotations

LINE_BREAK_CHARS: frozenset[str] = frozenset({"\r", "\n", "\v", "\f", "\u0085", "\u2028", "\u2029"})

DISALLOWED_INVISIBLE_CHARS: frozenset[str] = frozenset(
    {
        "\u00ad",
        "\u034f",
        "\u180e",
        "\u200b",
        "\u200c",
        "\u200e",
        "\u200f",
        "\u202a",
        "\u202b",
        "\u202c",
        "\u202d",
        "\u202e",
        *(chr(cp) for cp in range(0x2060, 0x2070)),
        "\ufeff",
    }
)

EMOJI_JOIN_CHARS: frozenset[str] = frozenset({"\u200d", "\ufe0f"})
