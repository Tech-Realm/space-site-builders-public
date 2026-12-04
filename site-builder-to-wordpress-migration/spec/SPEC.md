# site-builder-to-wordpress-migration

## Goal

Move a site between a hosted builder and WordPress with every old URL either preserved or 301-redirected, content and media intact, and the new site verified before DNS is switched.

## Steps

1. Crawl the old site and save the URL list: `python3 code/crawl_urls.py https://old.example > urls.txt`.
2. Export content: Squarespace Settings > Import/Export > WordPress (posts/pages XML); Wix/Webflow have no full export, copy pages and use the CMS CSV export where available.
3. On WordPress: Tools > Import > WordPress, tick 'download attachments'; rebuild layouts with the theme.
4. Map old URLs to new ones; add 301s (Redirection plugin or server rules) for every URL that changed.
5. Test on a temporary hostname; run the outcome check, then verify every URL in urls.txt returns 200 or 301 on the new site (`python3 code/check_urls.py urls.txt https://new.example`).
6. Switch DNS; re-submit the sitemap in Search Console.
7. WordPress OUT: All-in-One WP Migration / Duplicator or a host backup tarball (files + DB).

## Edge cases

- Squarespace image URLs live on its CDN: download them during import or they break after cancelling.
- Builder forms/booking widgets don't migrate; rebuild them.

## Don'ts

- Don't cancel the old plan until the new site has been live a week.
- Don't change URL slugs without a redirect.
- Never put a password, token or key value in this pack: use the env NAMES in pack.yaml and `lp key add NAME`.
