"""Literal, owned user instructions; assistant output never supplies constraints."""


def user_turns(conversation, previous):
    rows = [m for m in conversation['messages'] if m['role'] == 'user']
    if not previous:
        return []
    start = previous.get('start_message_id')
    if start is None:
        # Compatibility with pre-P0 task state, resolved only against owned rows.
        original = previous.get('original_request', previous.get('need'))
        matches = [m['id'] for m in rows if m['content'] == original]
        start = matches[-1] if matches else None
    index = next((n for n, m in enumerate(rows) if m['id'] == start), None)
    if index is None:
        return []
    return [{'message_id': m['id'], 'text': m['content']} for m in rows[index:]]
