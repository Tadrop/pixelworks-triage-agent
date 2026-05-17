"""Generate a deterministic anonymised past-tickets corpus for RAG seeding.

Run once: ``python scripts/generate_past_tickets.py``. Output is written to
``tests/fixtures/past_tickets.json``. The seed is fixed so the corpus is
reproducible across machines and CI runs.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "tests" / "fixtures" / "past_tickets.json"

CLIENTS = [
    "c_acme", "c_blue", "c_north", "c_summit", "c_ridge",
    "c_vinyl", "c_harbor", "c_moss", "c_kanawha", "c_dental",
]

TEMPLATES = {
    "content_update": [
        ("Update hours on contact page", 0.5, "Change opening hours on the contact page to new schedule."),
        ("Add new staff bio to team page", 1.0, "Add bio and photo for new hire to the team page."),
        ("Replace homepage hero image", 0.75, "Swap the hero banner image with the new seasonal photo."),
        ("Update pricing table", 1.25, "Adjust pricing tiers and feature list on pricing page."),
        ("Add blog post about new product launch", 1.5, "Publish announcement post with images and CTA."),
        ("Update copyright year in footer", 0.25, "Bump footer copyright year sitewide."),
        ("Replace expired promo banner", 0.5, "Remove outdated promo banner and restore default layout."),
        ("Update menu PDF download", 0.5, "Replace linked PDF with the latest menu version."),
        ("Add testimonial to homepage", 0.75, "Insert new client testimonial with photo to homepage carousel."),
        ("Update About Us copy", 1.0, "Rewrite About Us section per provided copy doc."),
    ],
    "bug_fix": [
        ("Contact form not submitting", 2.0, "Form submits but returns 500. Check SMTP relay and form plugin logs."),
        ("Broken link in main navigation", 0.5, "Top nav 'Services' link returns 404 — update target slug."),
        ("Mobile menu doesn't close after tap", 1.5, "Hamburger menu stays open after selecting an item on iOS Safari."),
        ("Search returns no results", 2.5, "Site search index appears stale or filter is misconfigured."),
        ("Newsletter signup throws error", 2.0, "Mailchimp integration returning invalid API key — re-auth."),
        ("Images failing to load on product page", 2.5, "CDN URLs in HTML are pointing at decommissioned bucket."),
        ("404 on old blog URL after slug change", 1.0, "Add 301 redirect from old URL to new."),
        ("Footer column misaligned on Firefox", 1.5, "Flexbox gap rule unsupported in old Firefox; add fallback."),
        ("Booking calendar shows wrong timezone", 2.0, "Event calendar plugin set to UTC, should be America/New_York."),
        ("Checkout button greyed out", 3.0, "JS error blocks submit handler when shipping country selected."),
    ],
    "design_change": [
        ("Change primary button colour to brand teal", 0.75, "Update CSS variable for primary button background and hover."),
        ("New homepage hero layout", 4.0, "Two-column hero with text left, image right; mobile stacks vertically."),
        ("Redesign pricing cards", 3.0, "Switch from list view to three-card layout with featured tier centred."),
        ("Update fonts to match new brand kit", 2.0, "Load new Google Fonts and update typography scale."),
        ("Add dark-mode toggle", 5.0, "Implement prefers-color-scheme and a manual switch in header."),
        ("Refresh footer layout", 1.5, "Restyle footer columns and add new newsletter signup."),
        ("Add product hover-state animations", 2.5, "Subtle zoom + shadow on hover for product cards."),
        ("Refresh About page imagery", 1.0, "Replace stock photos with team photos provided."),
        ("New 404 page design", 1.5, "Custom 404 illustration plus search bar and recent posts list."),
        ("Animated section reveals on scroll", 3.0, "Fade-in-on-scroll for homepage sections using intersection observer."),
    ],
    "plugin_issue": [
        ("Update WooCommerce to latest version", 1.5, "Apply minor version update and smoke-test checkout flow."),
        ("Yoast SEO plugin throwing PHP warnings", 1.0, "Warnings in admin after WP core update — bump plugin version."),
        ("Stripe plugin payment intent error", 3.0, "Some payment intents failing with idempotency-key collision."),
        ("Caching plugin breaking AJAX cart", 2.0, "Exclude cart fragments from page cache."),
        ("Form plugin double-sending submissions", 1.5, "Disable duplicate-submit safeguard misfire after AJAX retry."),
        ("Image-optimisation plugin license expired", 0.5, "Renew license and re-enable bulk optimisation."),
        ("Backup plugin failing nightly", 2.0, "Disk full on staging; rotate retention policy."),
        ("Booking plugin conflicts with theme", 2.5, "Theme overrides plugin template; create child-theme override."),
        ("Translation plugin missing strings", 2.0, "Re-scan template files and re-import .po strings."),
        ("Security plugin blocking legitimate logins", 1.5, "Whitelist office IPs in firewall rule."),
    ],
    "urgent_outage": [
        ("Site is down — 500 error sitewide", 3.5, "Origin returning 500 — likely PHP memory exhaustion. Restart php-fpm and raise memory limit."),
        ("SSL certificate expired", 1.0, "Renew certificate via ACME and force reissue."),
        ("Database connection refused", 4.0, "DB instance hit max connections; tune pool and recycle."),
        ("Payment gateway returning declines on all orders", 4.5, "Gateway API key rotated; update env and redeploy."),
        ("Site loading blank white page", 2.5, "Fatal PHP error after plugin auto-update; rollback plugin."),
        ("DNS resolution failure for primary domain", 3.0, "Registrar pushed bad NS records; revert and propagate."),
        ("CDN purge needed — stale cached pages", 1.0, "Full CDN purge after homepage redeploy."),
        ("WP admin locked out for owner", 1.5, "Restore admin user via WP-CLI and rotate password."),
        ("Login loop after plugin update", 2.0, "Session cookie domain mismatch; revert plugin to prior version."),
        ("Checkout completely broken on mobile", 3.5, "JS bundle hash mismatch after deploy; rebuild and redeploy.")
    ],
}


def main() -> None:
    rng = random.Random(20260516)
    tickets: list[dict] = []
    idx = 1
    # Build several variants of each template by perturbing wording slightly
    suffixes = ["", " (follow-up)", " — reported again", " on staging"]
    for rtype, items in TEMPLATES.items():
        for title, base_hours, desc in items:
            for s in suffixes[:3]:  # 3 variants per template = 30 per type ≈ 150 total
                hours = round(max(0.25, base_hours + rng.uniform(-0.25, 0.5)), 2)
                tickets.append({
                    "id": f"T-{idx:04d}",
                    "client_id": rng.choice(CLIENTS),
                    "request_type": rtype,
                    "title": title + s,
                    "description": desc,
                    "hours": hours,
                    "closed_at": f"2026-{rng.randint(1, 4):02d}-{rng.randint(1, 28):02d}",
                })
                idx += 1
    rng.shuffle(tickets)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(tickets, indent=2))
    print(f"Wrote {len(tickets)} tickets to {OUT}")


if __name__ == "__main__":
    main()
