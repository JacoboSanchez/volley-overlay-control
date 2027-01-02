import { describe, expect, it } from 'vitest';
import { iframeSrc } from '../utils/iframeSrc';

/** What a browser reads, which is what the site meant. */
const parsed = (code: string) =>
  new DOMParser().parseFromString(code, 'text/html').querySelector('iframe')?.getAttribute('src') ??
  null;

describe('iframeSrc', () => {
  it.each([
    '<iframe width="560" src="https://www.youtube.com/embed/abc?si=x" title="YouTube video player" frameborder="0" allow="accelerometer; autoplay" allowfullscreen></iframe>',
    '<iframe title="A > B" src="https://p.example/videos/embed/x?a=1&amp;b=2" sandbox="allow-scripts"></iframe>',
    '<div style="padding:56% 0 0 0"><iframe src="https://player.vimeo.com/video/1?badge=0&amp;autopause=0"></iframe></div><script src="https://player.vimeo.com/api/player.js"></script>',
    "<iframe data-src='no' src='//p.example/e/1' ></iframe>",
    '<IFRAME SRC=https://p.example/e/1?a=b width=1></IFRAME>',
    '<iframe\n  src = "https://p.example/e/1&#038;b=2&#x26;c=3"\n/>',
    '<iframe width="560"src="https://p.example/e/3"></iframe>',
    '<iframe title="src=x" src="https://p.example/e/2" src="https://other.example"></iframe>',
    '<!-- <iframe src="https://a.example/"> --><iframe src="https://b.example/"></iframe>',
    '<iframe allowfullscreen></iframe><p src="https://no.example">',
    '<iframe src=""></iframe>',
    '<iframes src="https://no.example"></iframes>',
    '<b>x</b>',
  ])('reads what a browser does: %s', (code) => {
    expect(iframeSrc(code)).toBe(parsed(code));
  });

  it('is quick with long text', () => {
    const start = performance.now();
    for (const part of ['<iframe ', ' src', '"a"', "='", '<!--', '&#', 'a=b ', '= ', '/ ']) {
      iframeSrc(`<iframe ${part.repeat(20_000)}`);
      iframeSrc(part.repeat(20_000));
    }
    expect(performance.now() - start).toBeLessThan(2000);
  });
});
