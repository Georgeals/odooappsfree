# -*- coding: utf-8 -*-
from odoo import fields

from . import models


def _post_init_save_existing_pages(env):
    """Save initial history snapshots for all existing website pages upon module installation."""
    pages = env['website.page'].sudo().search([('view_id', '!=', False)])
    saver_model = env['website.changes.saver'].sudo()
    default_lang = env.context.get('lang') or env.lang or 'en_US'

    vals_list = []
    for page in pages:
        view = page.view_id
        arch_data = view.with_context(lang=default_lang).arch or view.arch_base
        if not arch_data:
            continue
        vals_list.append({
            'page_id': page.id,
            'view_id': view.id,
            'saved_data': arch_data,
            'page_update_date': view.write_date or page.write_date or fields.Datetime.now(),
            'page_update_uid': view.write_uid.id or page.write_uid.id or env.uid,
            'lang': default_lang,
        })
    if vals_list:
        saver_model.create(vals_list)
