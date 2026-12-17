from odoo import models, fields


class ViewExtended(models.Model):
    _inherit = 'ir.ui.view'

    changes_ids = fields.One2many(
        comodel_name='website.changes.saver',
        inverse_name='view_id',
        string='Changes History',
    )

    def _create_website_history_snapshot(self, target_lang):
        """Create a website.changes.saver record for the current view."""
        self.ensure_one()
        arch_data = self.with_context(lang=target_lang).arch
        if not arch_data:
            return
        data = {
            'view_id': self.id,
            'saved_data': arch_data,
            'page_update_date': self.write_date or fields.Datetime.now(),
            'page_update_uid': self.write_uid.id or self.env.uid,
            'page_id': self.first_page_id.id if self.first_page_id else False,
            'lang': target_lang,
        }
        self.env['website.changes.saver'].sudo().create(data)

    def write(self, vals):
        track_history = (
            any(f in vals for f in ('arch', 'arch_base', 'arch_db'))
            and not self.env.context.get('skip_website_page_history')
            and not self.env.context.get('install_mode')
        )
        target_lang = self.env.context.get('lang') or self.env.lang
        if track_history:
            res = super(ViewExtended, self.with_context(skip_website_page_history=True)).write(vals)
        else:
            res = super().write(vals)

        if track_history:
            website_id = self.env.context.get('website_id')
            recorded_ids = set()
            for view in self:
                if view.type != 'qweb':
                    continue
                target_view = view
                if website_id and view.key and not view.website_id:
                    cow_view = self.env['ir.ui.view'].sudo().search([
                        ('key', '=', view.key),
                        ('website_id', '=', website_id),
                    ], limit=1)
                    if cow_view:
                        target_view = cow_view
                if target_view.id in recorded_ids:
                    continue
                if target_view.first_page_id or target_view.website_id:
                    recorded_ids.add(target_view.id)
                    target_view._create_website_history_snapshot(target_lang)

        return res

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

        super(ViewExtended, self.with_context(skip_website_page_history=True)).save(value, xpath=xpath)

        if current_website and self.key:
            website_specific_view = self.env['ir.ui.view'].search([
                ('key', '=', self.key),
                ('website_id', '=', current_website.id)
            ], limit=1)
            if website_specific_view:
                self = website_specific_view.with_context(self.env.context)

        self._create_website_history_snapshot(target_lang)
