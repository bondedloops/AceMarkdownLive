// HTML sanitization (ADR-010, REQ-20). Needs a DOM.
import createDOMPurify from 'dompurify';

export const PURIFY_CONFIG = {
  // A body element of an inert document: nothing loads before the URL changes.
  RETURN_DOM: true,
  FORCE_BODY: true,
  // Prefix each id and name with "user-content-", as GitHub does. This also
  // prevents DOM clobbering without the loss of heading IDs such as "title".
  SANITIZE_NAMED_PROPS: true,
  FORBID_TAGS: [
    'script', 'style', 'link', 'meta', 'base', 'iframe', 'frame', 'frameset', 'object', 'embed',
    'form', 'button', 'textarea', 'select', 'option', 'optgroup', 'dialog', 'template', 'math',
  ],
  FORBID_ATTR: ['style', 'action', 'formaction', 'background', 'ping', 'autofocus'],
};

let purify;

export function sanitize(html) {
  if (!purify) {
    purify = createDOMPurify(window);
    purify.addHook('uponSanitizeElement', (node, data) => {
      if (data.tagName === 'input') {
        // Only task list checkboxes, and always disabled.
        if ((node.getAttribute('type') || '').toLowerCase() === 'checkbox') node.setAttribute('disabled', '');
        else node.remove();
      } else if (data.tagName === 'svg' && !node.classList.contains('octicon')) {
        node.remove(); // GitHub removes inline SVG. Only our alert icons stay.
      }
    });
  }
  return purify.sanitize(html, PURIFY_CONFIG);
}
