from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError


class WebsiteChangesSaver(models.Model):
    _name = 'website.changes.saver'
    _description = 'Website Changes Saver'
    _order = 'page_update_date desc, id desc'

    page_id = fields.Many2one(
        'website.page',
        string='Page',
        readonly=True,
        ondelete='cascade',
        index=True,
    )
    view_id = fields.Many2one(
        'ir.ui.view',
        string='View',
        required=True,
        readonly=True,
        ondelete='cascade',
        index=True,
    )
    saved_data = fields.Text(
        string='Saved Data',
        required=True,
        readonly=True,
    )
    page_update_date = fields.Datetime(
        string='Update Date',
        readonly=True,
        default=fields.Datetime.now,
        index=True,
    )
    page_update_uid = fields.Many2one(
        'res.users',
        string='Updated By',
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    lang = fields.Char(
        string='Language',
        readonly=True,
        index=True,
        default=lambda self: self.env.context.get('lang') or self.env.lang,
    )
    lang_name = fields.Char(
        string='Language Name',
        compute='_compute_lang_name',
        store=True,
    )

    @api.depends('lang')
    def _compute_lang_name(self):
        lang_obj = self.env['res.lang'].sudo()
        langs = {l.code: l.name for l in lang_obj.with_context(active_test=False).search([])}
        for rec in self:
            rec.lang_name = langs.get(rec.lang, rec.lang) if rec.lang else ''

    def _compute_display_name(self):
        for rec in self:
            name = rec.page_id.name or rec.view_id.name or _("Change #%s", rec.id)
            date_str = fields.Datetime.to_string(rec.page_update_date) if rec.page_update_date else ""
            rec.display_name = f"{name} ({date_str})" if date_str else name

    def _check_designer_permission(self):
        if not self.env.user.has_group('website.group_website_designer'):
            raise AccessError(_("Access Denied: Only Website Editors and Designers can view, compare or restore page version history."))

    def action_compare(self):
        self._check_designer_permission()
        self.ensure_one()
        wizard = self.env['website.page.history.compare.wizard'].create({
            'change_id': self.id,
        })
        return {
            'name': _("Compare / Restore Version"),
            'type': 'ir.actions.act_window',
            'res_model': 'website.page.history.compare.wizard',
            'res_id': wizard.id,
            'view_mode': 'form',
            'target': 'new',
        }

    def action_restore(self):
        self._check_designer_permission()
        self.ensure_one()
        if not self.view_id or not self.saved_data:
            raise UserError(_("Revision #%s cannot be restored: view or saved data is missing.") % self.id)

        target_lang = self.lang or self.env.context.get('lang') or self.env.lang
        self.view_id.sudo().with_context(
            lang=target_lang,
            skip_website_page_history=True,
        ).write({'arch': self.saved_data})

        # Log the restore operation in history
        self.env['website.changes.saver'].sudo().create({
            'view_id': self.view_id.id,
            'saved_data': self.saved_data,
            'page_update_date': fields.Datetime.now(),
            'page_update_uid': self.env.uid,
            'page_id': self.page_id.id if self.page_id else False,
            'lang': target_lang,
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Success"),
                'message': _("Page version restored successfully."),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            }
        }
