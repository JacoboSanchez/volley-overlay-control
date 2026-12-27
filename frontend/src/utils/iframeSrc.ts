/** Where the first ``<iframe>`` outside a comment has its attributes. */
const IFRAME = /<!--[^]*?(?:-->|$)|<iframe(?=[\s/>])/gi;
/** One attribute: its name, and its value in quotes or not. */
const ATTRIBUTE = /[\s/]*([^\s/>=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>][^\s>]*)))?/y;

const NAMED: Record<string, string> = { amp: '&', quot: '"', apos: "'", lt: '<', gt: '>' };

function decode(text: string): string {
  return text.replace(
    /&(?:#(\d{1,7})|#x([\da-f]{1,6})|(amp|quot|apos|lt|gt));/gi,
    (all, dec, hex, name) => {
      if (name) return NAMED[name.toLowerCase()]!;
      const code = dec ? Number(dec) : parseInt(hex, 16);
      return code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : all;
    },
  );
}

/** The ``src`` of the first ``<iframe>`` in the code a site gives to embed a
 *  video, ``null`` without one. It is only read as text: nothing in the code
 *  is ever turned into a document. */
export function iframeSrc(code: string): string | null {
  IFRAME.lastIndex = 0;
  let tag = IFRAME.exec(code);
  while (tag && tag[0].startsWith('<!--')) tag = IFRAME.exec(code);
  if (!tag) return null;
  ATTRIBUTE.lastIndex = tag.index + tag[0].length;
  for (let found = ATTRIBUTE.exec(code); found; found = ATTRIBUTE.exec(code)) {
    if (found[1]!.toLowerCase() === 'src') {
      return decode(found[2] ?? found[3] ?? found[4] ?? '');
    }
  }
  return null;
}
