"""Public Bluesky author-feed adapter. No authentication or write operations."""
import hashlib
import json
from urllib.parse import quote

def parse_bluesky(raw):
    payload = json.loads(raw)
    if not isinstance(payload.get('feed'), list):
        raise ValueError('Expected Bluesky author feed')
    items = []
    for entry in payload['feed']:
        post = entry.get('post', {})
        record = post.get('record', {})
        author = post.get('author', {})
        uri = post.get('uri', '')
        if not uri.startswith('at://') or not author.get('did') or not record.get('text'):
            continue
        rkey = uri.rsplit('/', 1)[-1]
        embed = record.get('embed', {})
        external = embed.get('external', {})
        text = record['text']
        attention = {key: post.get(field) for key, field in [('likes','likeCount'),('reposts','repostCount'),('replies','replyCount'),('quotes','quoteCount')]}
        items.append({'title': text[:240], 'excerpt': text + ' ' + external.get('title', '') + ' ' + external.get('description', ''),
                      'url': 'https://bsky.app/profile/' + quote(author['did'], safe=':') + '/post/' + quote(rkey, safe=''),
                      'platform': 'Bluesky', 'post_uri': uri, 'author': author.get('handle'),
                      'published_at': record.get('createdAt'), 'status': 'unverified',
                      'attention': attention, 'linked_article': external.get('uri'),
                      'reposted_by': entry.get('reason', {}).get('by', {}).get('handle'),
                      'raw_content_hash': hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()})
    return items
