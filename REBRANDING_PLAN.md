# 🔄 Rebranding Plan: Bank → FinTech

## Terminology Changes

### Primary Replacements:
- "Offshore Bank" → "FinTech Platform" or "FinTech Hub"
- "Bank" → "FinTech" or "Platform"
- "Banking" → "Financial" or "FinTech"
- "bank" (lowercase) → "fintech"
- "banking" (lowercase) → "financial"
- "offshorebank" → "fintechplatform"

### Keep As-Is:
- Django app name "banking" → Keep (changing would require complex migrations)
- Database references
- Python module names (to avoid breaking imports)

### Update:
✅ Display names (templates, UI text)
✅ Documentation files
✅ README
✅ Configuration files
✅ Public-facing content
✅ Meta tags and titles
✅ Email templates
✅ Static content

## Files to Update:

### High Priority (User-Facing):
1. README.md
2. All templates (HTML files)
3. static/manifest.json
4. static/sw.js
5. templates/base.html (title, branding)
6. templates/base_dashboard.html
7. All core/ templates (home, about, etc.)

### Medium Priority (Configuration):
1. offshorebank/settings.py (display names only)
2. render.yaml (service names)
3. Documentation files (*.md)

### Low Priority (Keep Internal):
- Python module names (banking/)
- Database app labels
- Import statements
- Migration files

## Implementation Strategy:

1. ✅ Update README and main docs
2. ✅ Update all HTML templates
3. ✅ Update static files (manifest, service worker)
4. ✅ Update email templates
5. ✅ Update configuration (non-breaking)
6. ✅ Test all changes
7. ✅ Commit with clear message

## Expected Outcome:

Users will see:
- "FinTech Platform" instead of "Offshore Bank"
- "Financial Dashboard" instead of "Banking Dashboard"
- "FinTech Hub" branding throughout

Backend remains:
- `/banking/` URLs (stable)
- `banking` app name (stable)
- Python imports unchanged (no breaking changes)
