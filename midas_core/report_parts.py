"""Shared report splitting for the sender and read-only receipt verifier."""


def parts(text):
    """Stay within Telegram limits and use a stable send key for each part."""
    if len(text) <= 3800:
        return [text]
    header, _, body = text.partition("\n")
    chunks = []
    while body:
        stop = len(body) if len(body) <= 3500 else body.rfind("\n", 0, 3500)
        if stop <= 0:
            stop = 3500
        chunks.append(body[:stop])
        body = body[stop:].lstrip("\n")
    return [f"{header} | {i}/{len(chunks)}\n{chunk}" for i, chunk in enumerate(chunks, 1)]
