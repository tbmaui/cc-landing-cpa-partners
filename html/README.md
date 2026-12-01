# CPA Partners — plain HTML option

This folder is a deployment deliverable. It contains no WordPress/PHP/React dependency, Gutenberg comments or build step. Fonts and images are local.

## Option A: standalone document

Upload `page-imports/` to the site root so its files are served at `/page-imports/...`. Serve `index.html` at the intended page URL, including a nested URL if needed. This is the complete page-content document. The site's header, footer and navigation can surround it; they are not duplicated. The optional CAS-i voice widget is not automatically embedded. Opening index.html directly as a file will not resolve the site-root asset URLs.

## Option B: content inside the existing site

1. Upload `page-imports/` to the site root, outside the WordPress folders. Merge its css, fonts, images and js subfolders with the other page packages; every filename starts with `cpa-partners` to prevent overwrites.
2. Remove this page's previous imported stylesheet/script references, then load `/page-imports/css/cpa-partners.css` in the document head. Older page stylesheets still register shared font names and must not remain loaded beside the corrected export.
3. Place the contents of `content.html` in the site's content area. It contains its own main landmark; if your template already supplies `<main>`, change this outer tag to `<div>` while preserving its ID and classes.
4. Keep the generated site-root URLs. Images, CSS, JavaScript and CSS font/image URLs all use `/page-imports/...`; they work from nested page URLs without hand-editing links.
5. Load the scripts once, after the fragment or with `defer`:

```html
<script src="/page-imports/js/cpa-partners.js" defer></script>
<script src="/page-imports/js/cpa-partners-calculator.js" defer></script>
```

The CSS is scoped to `#cc-html-cc-landing-cpa-partners`. The actual brand font files remain Montserrat and Old Standard TT, but this page registers them under its own private family names so it cannot replace the header/footer fonts. The JavaScript also scopes page-content queries. Use one copy of this page per document. Keep the wrapper ID/classes, field names and calculator/dialog IDs intact. Enqueue scripts/styles through the CMS's supported mechanism if its editor strips them. Clear the page/CDN cache after replacing the old export.

## Forms and launch configuration

The consultation form, where present, preserves the existing theme's HubSpot integration. Production submissions require an HTTPS origin permitted by that service. No test leads were sent while preparing this package. The CPA application/referral forms are preview-only, and its commission terms are illustrative pending approval; connect an approved server/CRM route before launch. Do not treat a preview confirmation as a delivered lead.

Review the intended page URL, navigation links, SEO/canonical settings, form field mappings and any tracking configuration before publishing. Neither an HTML upload nor a theme update overwrites existing hosted pages automatically.

## Updating this export

Maintain the reviewed WordPress pattern/shared assets in the repository, then rebuild this HTML with `python tools/export_html.py` after installing `tools/requirements-export.txt`. PHP 8+ is needed only to rebuild, not to host the exported HTML.
