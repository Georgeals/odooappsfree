from odoo import fields

from . import models


def _post_init_save_existing_pages(env):
    """Save initial history snapshots for all existing website pages across active website languages."""
    pages = env['website.page'].sudo().search([('view_id', '!=', False)])
    saver_model = env['website.changes.saver'].sudo()
    default_website = env['website'].sudo().search([], limit=1)
    fallback_lang = (
        (default_website.default_lang_id.code if default_website and default_website.default_lang_id else False)
        or env.context.get('lang')
        or env.lang
        or 'en_US'
    )

    vals_list = []
    for page in pages:
        view = page.view_id
        website = page.website_id or default_website
        langs = website.language_ids.mapped('code') if website and website.language_ids else []
        if not langs:
            langs = [website.default_lang_id.code] if website and website.default_lang_id else [fallback_lang]

        for lang_code in langs:
            arch_data = view.with_context(lang=lang_code).arch or view.arch_base
            if not arch_data:
                continue
            vals_list.append({
                'page_id': page.id,
                'view_id': view.id,
                'saved_data': arch_data,
                'page_update_date': view.write_date or page.write_date or fields.Datetime.now(),
                'page_update_uid': view.write_uid.id or page.write_uid.id or env.uid,
                'lang': lang_code,
            })

    if vals_list:
        saver_model.create(vals_list)
