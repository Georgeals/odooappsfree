# -*- coding: utf-8 -*-
from odoo import models, fields


class ViewExtended(models.Model):
    _inherit = 'ir.ui.view'

    changes_ids = fields.One2many(
        comodel_name='website.changes.saver',
        inverse_name='view_id',
        string='Changes History',
    )

    def save(self, value, xpath=None):
        self.ensure_one()
        target_lang = self.env.context.get('lang') or self.env.lang
        current_website = self.env['website'].get_current_website()

        if xpath and self.key and current_website:
            website_specific_view = self.env['ir.ui.view'].search([
                ('key', '=', self.key),
                ('website_id', '=', current_website.id)
            ], limit=1)
            if website_specific_view:
                self = website_specific_view.with_context(self.env.context)

        super().save(value, xpath=xpath)

        if current_website and self.key:
            website_specific_view = self.env['ir.ui.view'].search([
                ('key', '=', self.key),
                ('website_id', '=', current_website.id)
            ], limit=1)
            if website_specific_view:
                self = website_specific_view.with_context(self.env.context)

        data = {
            'view_id': self.id,
            'saved_data': self.with_context(lang=target_lang).arch,
            'page_update_date': self.write_date or fields.Datetime.now(),
            'page_update_uid': self.write_uid.id or self.env.uid,
            'page_id': self.first_page_id.id if self.first_page_id else False,
            'lang': target_lang,
        }

        self.env['website.changes.saver'].sudo().create(data)
